"""A interação da vista de espectro: os cursores, os valores sob o mouse, o clique, a seleção, as escalas travadas e as medidas.

Um mixin da ``VistaDeEspectro`` (EST-02): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from shiboken6 import isValid

from .... import preferencias
from ....componentes.numeros import decimal, formatar_com_incerteza, formatar_si
from ....dados import espectros as esp
from ....graficos.clique import distancia_a_linha, mais_perto
from ....graficos.traco_lod import TracoLOD
from ....modelo.objetos import Traco
from ....tema.aplicar import aparencia
from ....tema.tokens import cor_do_traco
from ..acoes_da_escala import atualizar_acoes_da_escala, estado_do_chip
from ..medidas import LinhaDaTabela, MedidasDaVista, dica_do_orcamento, nota_da_incerteza, numero_para_planilha
from .comuns import ResultadoDoTraco

if TYPE_CHECKING:
    from ..vista_espectro import VistaDeEspectro


class InteracaoDaVistaDeEspectro:
    # ------------------------------------------------------------------ as escalas dos traços

    def _candidatos_para_grudar(self: VistaDeEspectro, _caixa, x0: float, x1: float) -> tuple[np.ndarray, np.ndarray]:
        """Os picos (os máximos locais) das curvas visíveis entre ``x0`` e ``x1`` (no eixo: o log10 da frequência
        logarítmica), com a escala própria de cada curva; sem pico ali, o ponto mais alto do trecho."""
        xs, ys = [], []
        for item in self.curvas.values():
            if not item.isVisible():
                continue
            if isinstance(item, TracoLOD):  # a frequência linear: os bins ou, de longe, os extremos de cada coluna
                x, y = item.candidatos(x0, x1)
                ordem = np.lexsort((y, x))
                x, y = x[ordem], y[ordem]
                dentro = np.arange(len(x))
            else:
                x, y = item.getData()
                if x is None or y is None or len(x) < 3:
                    continue
                t = item.transform()
                x = np.asarray(x, dtype=float) * t.m11() + t.dx()
                y = np.asarray(y, dtype=float) * t.m22() + t.dy()
                dentro = np.flatnonzero((x >= min(x0, x1)) & (x <= max(x0, x1)) & np.isfinite(y))
            if not len(dentro):
                continue
            meio = dentro[(dentro > 0) & (dentro < len(y) - 1)]
            picos = meio[(y[meio] >= y[meio - 1]) & (y[meio] >= y[meio + 1])]
            if not len(picos):
                picos = dentro[[int(np.argmax(y[dentro]))]]
            xs.append(x[picos])
            ys.append(y[picos])
        if not xs:
            return np.empty(0), np.empty(0)
        return np.concatenate(xs), np.concatenate(ys)

    def _selecionados_aqui(self: VistaDeEspectro) -> list[Traco]:
        return [t for t in self.selecao.tracos if t in self.curvas]

    def destravar_selecionados(self: VistaDeEspectro, destravar: bool = True) -> None:
        """O cadeado: os traços selecionados passam a ter a escala do Y deles (ou voltam a andar com os outros)."""
        self.escalas.travar(self._selecionados_aqui(), travar=not destravar)
        self._escalas_mudaram()

    def igualar_escalas(self: VistaDeEspectro) -> None:
        """ "Mesma escala": os selecionados (sem seleção, todos os traços) voltam à escala comum."""
        self.escalas.igualar(self._selecionados_aqui() or list(self.curvas))
        self._escalas_mudaram()

    def _travado_e_comum(self: VistaDeEspectro, traco: Traco) -> tuple[bool, bool]:
        return self.escalas.travado(traco), self.escalas.escala(traco).comum

    def _escala_mudou(self: VistaDeEspectro, traco: Traco) -> None:
        """A escala de um traço mudou (um gesto, o ajuste): as marcas dele e, se ela passou da comum para a própria
        (ou voltou), o chip, os botões e o rótulo."""
        if not isValid(self):
            return
        self._espera_das_marcas.start()
        if self._estados_da_escala.get(traco) != self._travado_e_comum(traco):
            self._escalas_mudaram()

    def _escalas_mudaram(self: VistaDeEspectro) -> None:
        """Um traço foi destravado, travado ou igualado: os chips, os botões e o rótulo do eixo."""
        if not isValid(self):
            return
        self._estados_da_escala = {t: self._travado_e_comum(t) for t in self.curvas}
        for traco, chip in self.chips.items():
            chip.definir(escala=estado_do_chip(*self._travado_e_comum(traco)))
        selecionados = self._selecionados_aqui()
        atualizar_acoes_da_escala(
            self.acao_destravar,
            self.acao_igualar,
            [self._travado_e_comum(t) for t in selecionados],
            [self._travado_e_comum(t) for t in (selecionados or list(self.curvas))],
        )
        self._rotular_y()

    def _selecao_mudou(self: VistaDeEspectro, selecionados) -> None:
        """O traço selecionado (num chip, numa curva, em outra vista) acende o chip e vem para cima no desenho."""
        if not isValid(self):
            return
        for traco, chip in self.chips.items():
            chip.definir(selecionado=traco in selecionados)
        for traco, item in self.curvas.items():
            item.setZValue(10 if traco in selecionados else 0)
        self.escalas.definir_selecao(selecionados)
        self._escalas_mudaram()

    def _clique_no_grafico(self: VistaDeEspectro, evento) -> None:
        """Um clique numa curva seleciona o traço dela (e o inspetor mostra o traço e a análise do espectro), e no
        vazio tira a seleção. Em cima dos eixos, nada. O segundo clique de um duplo clique também não faz nada: o
        primeiro já selecionou, e o zoom fica onde o usuário o pôs."""
        vb = self.grafico.getViewBox()
        if evento.button() != Qt.MouseButton.LeftButton or evento.double():
            return
        if not vb.sceneBoundingRect().contains(evento.scenePos()):
            return
        ponto = vb.mapSceneToView(evento.scenePos())
        self.tracoClicado.emit(self.traco_em(ponto.x(), ponto.y()), evento.modifiers())

    def traco_em(self: VistaDeEspectro, x: float, y: float) -> Traco | None:
        """O traço da curva mais perto de ``(x, y)`` (nas unidades da vista) dentro do alcance do clique; empatados,
        o desenhado por cima (``graficos/clique.py``)."""
        largura, altura = self.grafico.getViewBox().viewPixelSize()
        candidatos = []
        for k, (traco, item) in enumerate(self.curvas.items()):
            if not item.isVisible():
                continue
            if isinstance(item, TracoLOD):
                distancia = item.distancia_em_pixels(x, y)
            else:  # a envoltória da frequência log: a linha que está desenhada
                xs, ys = item.getData()
                e = self.escalas.escala(traco)
                distancia = (
                    math.inf
                    if xs is None or ys is None
                    else distancia_a_linha(x, y, e.x.k * xs + e.x.c, e.y.k * ys + e.y.c, largura, altura)
                )
            candidatos.append((distancia, (item.zValue(), k), traco))
        return mais_perto(candidatos)

    # ------------------------------------------------------------------ as ajudas de leitura

    def _n_picos(self: VistaDeEspectro) -> int:
        return self.opcoes.picos if self.acao_picos.isChecked() else 0

    def _f(self: VistaDeEspectro, x: float) -> float:
        """A frequência de uma posição no eixo (o inverso de ``_x``)."""
        return 10 ** min(max(float(x), -3.0), 9.0) if self.opcoes.frequencia_log else float(x)

    def _pixel_em_hz(self: VistaDeEspectro, f: float) -> float:
        """Quantos Hz cabem num pixel perto de ``f`` (na log, depende da frequência)."""
        vb = self.grafico.getViewBox()
        x0, x1 = vb.viewRange()[0]
        por_pixel = (x1 - x0) / max(vb.width(), 1.0)
        if self.opcoes.frequencia_log:
            return f * (10**por_pixel - 1)
        return por_pixel

    def _mais_alto_perto(self: VistaDeEspectro, d: esp.Desenho, f: float, pixels: float) -> int:
        """O bin mais alto a até ``pixels`` pixels de ``f`` (de perto, o bin mais próximo)."""
        largura = pixels * self._pixel_em_hz(f)
        i0, i1 = d.indice(f - largura), d.indice(f + largura) + 1
        return i0 + int(np.argmax(d.niveis[i0:i1]))

    def _unidade_do_nivel(self: VistaDeEspectro, r: ResultadoDoTraco) -> str:
        return r.unidade if self.opcoes.escala == "rms" else ("dBc" if self.opcoes.escala == "dbc" else "dB")

    def _texto_do_nivel(self: VistaDeEspectro, valor: float, r: ResultadoDoTraco, orcamento=None) -> str:
        """O nível na escala da vista, com o ± se há um orçamento e ele está ligado. Em dB, o maior dos dois lados do
        intervalo, que não é simétrico; perto do ruído, quando ele chega ao zero, não há um ± em dB."""
        if not preferencias.incerteza_nas_medidas():
            orcamento = None
        if self.opcoes.escala == "rms":
            return (
                formatar_com_incerteza(valor, orcamento.expandida, r.unidade)
                if orcamento is not None
                else formatar_si(valor, r.unidade, 5)
            )
        lado = max(abs(x) for x in orcamento.em_db) if orcamento is not None else math.inf
        mais = f" ± {lado:.2f}" if lado < 100 else ""
        return decimal(f"{valor:.2f}{mais} {self._unidade_do_nivel(r)}").replace("-", "−")

    def _ligar_cursores(self: VistaDeEspectro, ligar: bool) -> None:
        if ligar:
            x0, x1 = self.grafico.getViewBox().viewRange()[0]
            self.cursores.ligar((self._f(x0), self._f(x1)))
        else:
            self.cursores.desligar()

    def _andar_escolhido(self: VistaDeEspectro, dx: int, dy: int, grande: bool) -> bool:
        """As setas andam primeiro a anotação escolhida (1 px; Shift: 10) e o cursor escolhido (um bin; Shift: 10);
        sem nada escolhido (ou depois do Esc), o gráfico."""
        passos = 10 if grande else 1
        if self.anotacoes.empurrar(dx * passos, -dy * passos):
            return True
        return bool(dx) and self.andar_cursor(dx * passos)

    def _esc(self: VistaDeEspectro) -> None:
        if self.ferramentas.esc() or self.anotacoes.esc():
            return
        self.cursores.soltar()

    def andar_cursor(self: VistaDeEspectro, passos: int) -> bool:
        """As setas: o cursor ativo anda ``passos`` bins (do primeiro traço)."""
        d = next((r.desenho for r in self.resultados if r.desenho is not None), None)
        return d is not None and self.cursores.andar(passos, d.df)

    def medidas(self: VistaDeEspectro) -> MedidasDaVista | None:
        """As medidas dos cursores: a frequência de C1 e de C2, Δf, e o nível de cada traço no bin de cada um e a
        diferença, na escala da vista (para a tabela de Medidas)."""
        regiao = self.cursores.posicoes
        prontos = [r for r in self.resultados if r.desenho is not None]
        if regiao is None:
            return None
        c1, c2 = regiao
        resumo = self.tr("Cursores: {} → {} · Δf {}").format(
            formatar_si(c1, "Hz", 7), formatar_si(c2, "Hz", 7), formatar_si(c2 - c1, "Hz", 6)
        )
        colunas = (self.tr("Nível em C1"), self.tr("Nível em C2"), self.tr("Δ nível"))
        titulos = ["Traço", "Unidade", "C1 (Hz)", "C2 (Hz)", "Nível em C1", "Nível em C2", "Δ nível"]
        titulos += ["u(C1) (RMS)", "u(C2) (RMS)", "k"]
        linhas, planilha, sem_a_sonda, com_orcamento = [], ["\t".join(titulos)], False, False
        for r in prontos:
            d = r.curva
            n1, n2 = d.nivel_em(c1), d.nivel_em(c2)
            delta = (
                formatar_si(n2 - n1, r.unidade, 5)
                if self.opcoes.escala == "rms"
                else decimal(f"{n2 - n1:.2f} dB").replace("-", "−")
            )
            textos, dicas, us = [], [], []
            niveis, motivo = r.incerteza
            for f, n in ((c1, n1), (c2, n2)):
                o = niveis.no_bin(f) if niveis is not None else None
                textos.append(self._texto_do_nivel(n, r, o))
                dicas.append(dica_do_orcamento(o, r.unidade, motivo))
                us.append(o.u if o is not None else None)
                com_orcamento |= o is not None
                sem_a_sonda |= o is not None and bool(o.faltando)
            linhas.append(LinhaDaTabela(r.traco, (*textos, delta), (*dicas, "")))
            planilha.append(
                "\t".join(
                    [
                        r.traco.nome,
                        self._unidade_do_nivel(r),
                        numero_para_planilha(c1),
                        numero_para_planilha(c2),
                        numero_para_planilha(n1),
                        numero_para_planilha(n2),
                        numero_para_planilha(n2 - n1),
                        *(numero_para_planilha(u) for u in us),
                        "2" if us[0] is not None else "",
                    ]
                )
            )
        nota = nota_da_incerteza(sem_a_sonda) if com_orcamento and preferencias.incerteza_nas_medidas() else ""
        return MedidasDaVista(resumo, colunas, tuple(linhas), "\n".join(planilha) + "\n", nota)

    def _ligar_valores(self: VistaDeEspectro, ligar: bool) -> None:
        if not ligar:
            self.valor_no_mouse.hide()
            self.ponto_no_mouse.hide()

    def _mouse_movido(self: VistaDeEspectro, posicao) -> None:
        """Os valores sob o mouse: a frequência e o nível do bin mais alto da coluna de pixel de cada traço (de perto,
        o bin mais próximo)."""
        if not self.acao_valores.isChecked() or not isValid(self):
            return
        vb = self.grafico.getViewBox()
        prontos = [r for r in self.resultados if r.desenho is not None]
        if not prontos or not vb.sceneBoundingRect().contains(posicao):
            self.valor_no_mouse.hide()
            self.ponto_no_mouse.hide()
            return
        ponto = vb.mapSceneToView(posicao)
        f = self._f(ponto.x())
        linhas, xs, ys, cores = [], [], [], []
        t = aparencia().tema
        for r in prontos:
            d = r.curva
            i = self._mais_alto_perto(d, f, 0.5)
            fi, nivel = d.f0 + i * d.df, float(d.niveis[i])
            linhas.append(f"{self._texto_do_nivel(nivel, r)} em {formatar_si(fi, 'Hz', 7)}")
            xs.append(self._x(max(fi, d.df) if self.opcoes.frequencia_log else fi))
            ys.append(self.escalas.escala(r.traco).y.na_vista(nivel))
            cores.append(pg.mkBrush(QColor(cor_do_traco(r.traco.receita.cor, t)[0])))
        self.valor_no_mouse.setText("\n".join(linhas))
        self.valor_no_mouse.setPos(ponto)
        self.valor_no_mouse.show()
        self.ponto_no_mouse.setData(xs, ys, brush=cores)
        self.ponto_no_mouse.show()

    def soltar(self: VistaDeEspectro) -> None:
        """A vista vai sair: a conta em andamento é cancelada."""
        if self._tarefa is not None and self._tarefa.ativa:
            self._tarefa.cancelar()
        self._espera.stop()
        self.memoria.largar(id(self))

    def emitir_regiao(self: VistaDeEspectro) -> None:
        """As medidas dos cursores para a tabela de Medidas (sem os cursores, nada a medir)."""
        if isValid(self):
            self.medidasMudaram.emit(self.medidas())

    # ------------------------------------------------------------------ o desenho

    def niveis(self: VistaDeEspectro, resultado: ResultadoDoTraco) -> np.ndarray:
        """Os níveis de um traço na escala da vista (todos os bins)."""
        return resultado.curva.niveis

    def fundamental(self: VistaDeEspectro) -> float | None:
        """A fundamental que sincronizou o primeiro espectro mostrado (None: Welch, ou sem sincronismo)."""
        return next(
            (r.espectro.f0_hz for r in self.resultados if r.espectro is not None and r.espectro.f0_hz is not None), None
        )

    def mostrar_anotacao(self: VistaDeEspectro, aberta: bool = True) -> None:
        """Abre (ou fecha) a barra de anotação. Fechada, a ferramenta volta a ser a de escolher. Aberta, o V e o G
        são das ferramentas dela (escolher e a região)."""
        self.ferramentas.ceder_teclas((self.acao_valores, self.ferramentas.acao_grade), aberta)
        self.barra_de_anotacao.setVisible(aberta)
        self.barra_de_anotacao.atalhos_ligados(aberta)
        if not aberta:
            self.anotacoes.definir_ferramenta("selecionar")
        if self.acao_anotar.isChecked() != aberta:
            self.acao_anotar.setChecked(aberta)
