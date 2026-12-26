"""Medir ciclos com os cursores (docs/plan-v1.5.md, CUR-01): "C1 e C2 em N ciclos" põe os dois em zeros da fundamental, e as
Medidas mostram a frequência que eles dão, com a incerteza, e a fase dos outros traços em relação ao primeiro.

A conta é a dos pontos da onda (``dados/pontos_da_onda.py``), em segundo plano, só do trecho que os N ciclos ocupam.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QDialog, QInputDialog, QMenu
from shiboken6 import isValid
from supraharmonicos.api import ErroSHAN

from ... import idioma
from ...componentes.toast import Toast
from ...dados import pontos_da_onda as onda
from ...idioma import N_
from ...servicos.medidas import CiclosMedidos, valores_no_trecho

if TYPE_CHECKING:
    from collections.abc import Iterator

    from ...modelo.objetos import Traco
    from .vista_tempo import VistaDeTempo

CICLOS = (1, 2, 5, 10, 12)
NOTAS = {10: N_("a janela de 200 ms, em 50 Hz"), 12: N_("a janela de 200 ms, em 60 Hz")}
F_MINIMA_HZ = 45.0
"""A menor frequência da rede com que se calcula quanto tempo os ciclos ocupam."""
FOLGA_NA_TELA = 0.08


def _achar_os_zeros(planos: list[tuple], cancelado) -> tuple[dict, str] | None:
    """Os pontos da onda de cada traço dos ``planos`` e o motivo do primeiro sem eles (numa tarefa, fora da interface)."""
    achados, motivo = {}, ""
    for traco, chave, inicio, fim, fonte, r, contexto in planos:
        if cancelado():
            return None
        try:
            valores, t0, taxa = valores_no_trecho(fonte, r, inicio, fim, contexto)
            achados[traco] = (chave, onda.achar(valores, taxa, t0=t0))
        except (onda.SemPontos, ErroSHAN, OSError) as erro:
            motivo = motivo or str(erro)
    return achados, motivo


class MedidorDeCiclos(QObject):
    def __init__(self, vista: VistaDeTempo):
        super().__init__(vista)
        self.vista = vista
        self.pedir_numero = self._pedir_numero  # os testes trocam (o diálogo do sistema)
        self._pontos: dict[Traco, tuple[tuple, onda.PontosDaOnda]] = {}
        self._tarefa = None

    # ------------------------------------------------------------------ o menu dos cursores

    def menu(self) -> QMenu:
        menu = QMenu(self.vista)
        menu.setObjectName("menu_dos_cursores")
        for n in CICLOS:
            nome = idioma.t("C1 e C2 em 1 ciclo") if n == 1 else idioma.t("C1 e C2 em {} ciclos").format(n)
            if n in NOTAS:
                nome += f" ({idioma.t(NOTAS[n])})"
            menu.addAction(nome, lambda n=n: self.medir(n))
        menu.addAction(idioma.t("Outro número de ciclos…"), self._outro)
        return menu

    def _outro(self) -> None:
        n = self.pedir_numero()
        if n:
            self.medir(n)

    def _pedir_numero(self) -> int | None:
        dialogo = QInputDialog(self.vista)
        dialogo.setInputMode(QInputDialog.InputMode.IntInput)
        dialogo.setWindowTitle(idioma.t("Medir ciclos"))
        dialogo.setLabelText(idioma.t("Quantos ciclos entre o C1 e o C2:"))
        dialogo.setIntRange(1, 3000)
        dialogo.setIntValue(20)
        aceito = dialogo.exec() == QDialog.DialogCode.Accepted
        dialogo.deleteLater()
        return dialogo.intValue() if aceito else None

    # ------------------------------------------------------------------ pôr os cursores

    def _a_vista(self) -> list[Traco]:
        """Os traços à vista, o selecionado primeiro."""
        aqui = [t for t, item in self.vista.itens.items() if isValid(item) and item.isVisible()]
        selecionados = set(self.vista._tracos_selecionados_aqui())
        return sorted(aqui, key=lambda t: t not in selecionados)

    def medir(self, n: int) -> bool:
        """Põe o C1 num zero subindo da fundamental (o mais perto dele, ou o primeiro da janela) e o C2 ``n`` ciclos
        depois. Devolve se a conta começou."""
        vista, tracos = self.vista, self._a_vista()
        janela = vista.janela_de_tempo()
        if not tracos or janela is None:
            return False
        ligados = vista.cursores is not None
        partida = min(vista.cursores) if vista.cursores is not None else janela[0]
        planos = self._planejar(tracos, n, partida)
        if not planos:
            return False

        def chegou(tarefa) -> None:
            if isValid(self) and isValid(self.vista) and tarefa is self._tarefa:
                self._tarefa = None
                if tarefa.estado == "concluida" and tarefa.resultado is not None:
                    self._por(n, partida, ligados, *tarefa.resultado)

        if self._tarefa is not None:
            self._tarefa.cancelar()
        self._tarefa = vista.materializacoes.tarefas.iniciar(
            "Medir ciclos",
            lambda _progresso, cancelado: _achar_os_zeros(planos, cancelado),
            "medir ciclos",
            mostrar=False,
            ao_terminar=chegou,
        )
        return True

    def _planejar(self, tracos, n: int, partida: float) -> list[tuple]:
        """O trecho a ler de cada traço para achar os zeros de ``n`` ciclos a partir de ``partida``; vazio (com o aviso)
        se não cabe de uma vez."""
        vista, planos = self.vista, []
        for traco in tracos:
            fonte, r = vista._fonte_do(traco), traco.receita
            chave = vista.pontos_do_ima.chave_dos_dados(traco)
            if fonte is None or chave is None:
                continue
            a = vista._tempo_de(traco).no_traco(partida)
            inicio, fim = a - (onda.MARGEM_CICLOS + 1) / F_MINIMA_HZ, a + (n + 1 + onda.MARGEM_CICLOS) / F_MINIMA_HZ
            if (fim - inicio) * fonte.canal(r.canal).taxa_hz > onda.MAXIMO_DE_AMOSTRAS:
                cabem = math.floor(onda.MAXIMO_DE_AMOSTRAS / fonte.canal(r.canal).taxa_hz * F_MINIMA_HZ)
                cabem -= 2 * onda.MARGEM_CICLOS + 2
                self._dizer(idioma.t("Ciclos demais para medir de uma vez: até {} nesta captura").format(max(cabem, 1)))
                return []
            contexto = None if r.cadeia.vazia else vista.materializacoes.contexto(fonte, r.canal)
            planos.append((traco, chave, inicio, fim, fonte, r, contexto))
        return planos

    def _por(self, n: int, partida: float, ligados: bool, achados: dict, motivo: str) -> None:
        self._pontos = achados
        traco = next(iter(achados), None)
        if traco is None:
            self._dizer(idioma.t("Sem os zeros da fundamental: {}").format(idioma.t(motivo)))
            return
        x, zeros = self.vista._tempo_de(traco), achados[traco][1].subindo
        a = x.no_traco(partida)
        if len(zeros) <= n:
            self._dizer(idioma.t("Não há {} ciclos inteiros a partir daqui").format(n))
            return
        i = int(np.argmin(np.abs(zeros - a))) if ligados else int(np.searchsorted(zeros, a))
        i = min(i, len(zeros) - 1 - n)  # perto do fim da captura: os últimos n ciclos
        c1, c2 = sorted((x.na_vista(float(zeros[i])), x.na_vista(float(zeros[i + n]))))
        self.vista.ligar_cursores(True)
        self.vista.cursores = [c1, c2]
        self.vista._cursores.mudou.emit()
        janela = self.vista.janela_de_tempo()
        if janela is None or c1 < janela[0] or c2 > janela[1]:
            folga = FOLGA_NA_TELA * (c2 - c1)
            self.vista.mostrar_tempo(c1 - folga, c2 + folga, animar=True)

    def _dizer(self, texto: str) -> None:
        Toast.mostrar(self.vista.window(), texto)

    # ------------------------------------------------------------------ o que os cursores medem

    def _ondas(self, traco: Traco) -> Iterator[onda.PontosDaOnda]:
        """As ondas que se conhecem do traço: a da última medida e a do ímã."""
        chave, pontos = self._pontos.get(traco, (None, None))
        if pontos is not None and chave == self.vista.pontos_do_ima.chave_dos_dados(traco):
            yield pontos
        do_ima = self.vista.pontos_do_ima.da_onda(traco)
        if do_ima is not None and do_ima.f1_hz is not None:
            yield do_ima

    def entre(self, este: float, outro: float) -> CiclosMedidos | None:
        """Com os dois instantes (da vista) no mesmo ponto da onda de um traço (dois zeros subindo, dois picos), quantos
        ciclos há entre eles, a frequência e as fases; senão, ``None``."""
        tracos = self._a_vista()
        for traco in tracos:
            x = self.vista._tempo_de(traco)
            a, b = sorted((x.no_traco(este), x.no_traco(outro)))
            for p in self._ondas(traco):
                if n := p.ciclos_entre(a, b):
                    f = n / (b - a)
                    u = None if p.u_do_zero_s is None else f * math.sqrt(2) * p.u_do_zero_s / (b - a)
                    return CiclosMedidos(traco, n, f, u, self._fases(traco, p, sorted((este, outro)), tracos))
        return None

    def _fases(self, traco: Traco, p: onda.PontosDaOnda, regiao: list[float], tracos: list[Traco]) -> dict:
        """A fase de cada outro traço em relação a ``traco``, em graus (negativa: atrasado), na média da região."""
        fases = {}
        x = self.vista._tempo_de(traco)
        for outro in tracos:
            if outro is traco:
                continue
            q = next((q for q in self._ondas(outro) if q.referencia == p.referencia), None)
            if q is None:
                continue
            y = self.vista._tempo_de(outro)
            fase = onda.fase_entre(
                p, q, [(x.no_traco(t), y.no_traco(t)) for t in np.linspace(regiao[0], regiao[1], 65)]
            )
            if fase is not None:
                fases[outro] = fase
        return fases


__all__ = ["CICLOS", "MedidorDeCiclos"]
