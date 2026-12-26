"""Os pedidos da vista de espectro à cadeia: a vista de tempo ligada, os trechos, o cálculo e os resultados de cada traço.

Um mixin da ``VistaDeEspectro`` (EST-02): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from typing import TYPE_CHECKING

import supraharmonicos.api as api
from PySide6.QtCore import QTimer
from shiboken6 import isValid

from ....componentes.esqueleto import EsqueletoAdiado
from ....dados import espectros as esp
from ....dados.mapeados import soltar_paginas
from ..vista_base import nota_dos_ruins
from .comuns import AMOSTRAS_PARA_MOSTRAR_A_TAREFA, ResultadoDoTraco

if TYPE_CHECKING:
    from ..vista_espectro import VistaDeEspectro
    from ..vista_tempo import VistaDeTempo


class PedidosDaVistaDeEspectro:
    # ------------------------------------------------------------------ a vista de tempo ligada

    def vista_de_tempo(self: VistaDeEspectro) -> VistaDeTempo | None:
        """O widget da vista de tempo ligada (ou None, se ela fechou)."""
        widget = self._achar_vista_de_tempo(self.opcoes.vista_de_tempo)
        if widget is not self._tempo:
            if self._tempo is not None and isValid(self._tempo):
                for sinal, slot in self._ligacoes():
                    try:
                        sinal.disconnect(slot)
                    except (RuntimeError, TypeError):
                        pass
            self._tempo = widget
            if widget is not None:
                for sinal, slot in self._ligacoes():
                    sinal.connect(slot)
        return widget

    def _ligacoes(self: VistaDeEspectro):
        t = self._tempo
        assert t is not None  # quem chama acabou de o ver
        return (
            (t.regiaoMudou, self._regiao_de_la),
            (t.vista.tracoEntrou, self._tracos_de_la),
            (t.vista.tracoSaiu, self._tracos_de_la),
            (t.vista.tracoMudou, self._traco_de_la),
        )

    def _vistas_do_projeto(self: VistaDeEspectro, *_):
        if isValid(self):
            QTimer.singleShot(0, self._pedir)  # o widget da vista nova nasce depois do sinal

    def _regiao_de_la(self: VistaDeEspectro, *_):
        if self.opcoes.trecho != "captura":
            self._pedir()

    def _tracos_de_la(self: VistaDeEspectro, *_):
        self._pedir()

    def _traco_de_la(self: VistaDeEspectro, _traco, campos):
        if campos & {
            "cadeia",
            "ganho",
            "visivel",
            "cor",
            "aparencia",
            "nome",
            "deslocamento_s",
            "unidade",
            "fonte",
            "ruins",
        }:
            self._pedir()

    def _materializacao_mudou(self: VistaDeEspectro, estado) -> None:
        if isValid(self) and estado.pronta is not None and any(r.aguardando for r in self.resultados):
            self._pedir()
        if isValid(self):
            self._mostrar_progresso()

    # ------------------------------------------------------------------ a conta

    def _pedir(self: VistaDeEspectro, *_) -> None:
        if isValid(self):
            self._espera.start()

    def _trechos(self: VistaDeEspectro) -> tuple[list, str]:
        """Os pedidos de cada traço visível da vista de tempo, e uma nota sobre o trecho."""
        tempo = self.vista_de_tempo()
        if tempo is None:
            return [], self.tr("Nenhuma vista de tempo para seguir: plote um canal.")
        o, nota = self.opcoes, ""
        janela = tempo.janela_de_tempo()
        regiao = janela
        if o.trecho == "cursores":
            if tempo.cursores is None:
                nota = self.tr("Sem os cursores na vista de tempo (C): a janela visível.")
            else:
                regiao = (min(tempo.cursores), max(tempo.cursores))
        pedidos, ruins = [], 0
        for traco in tempo.vista.tracos:
            r = traco.receita
            if not r.visivel:
                continue
            try:
                fonte = self.projeto.fonte(r.fonte)
            except KeyError:
                continue
            if fonte.esta_ausente:
                continue
            canal = fonte.canal(r.canal)
            n = len(canal.amostras)
            if o.trecho == "captura" or regiao is None:
                a, b = 0, n
            else:
                inicio, fim = tempo.regiao_do_traco(traco, *regiao)  # o trecho dele na tela (tempo próprio)
                a = int(min(max(round((inicio - r.deslocamento_s) * canal.taxa_hz), 0), n))
                b = int(min(max(round((fim - r.deslocamento_s) * canal.taxa_hz), 0), n))
            trecho = self.materializacoes.trecho(fonte, traco, a, b)
            ruins = max(ruins, len(trecho.ruins_dentro))
            pedidos.append((traco, self.materializacoes.identidade(fonte, r), r.unidade_de(canal.unidade), trecho))
        return pedidos, " · ".join(filter(None, (nota, nota_dos_ruins(ruins))))

    def trechos_da_conta(self: VistaDeEspectro) -> list:
        return [(traco, trecho) for traco, _identidade, _unidade, trecho in self._trechos()[0]]

    def _calcular(self: VistaDeEspectro) -> None:
        """Calcula o que falta (o espectro de um trecho novo, o desenho de uma escala nova) em segundo plano; o que
        já foi calculado é reaproveitado, e sem nada novo a vista só se redesenha."""
        if not isValid(self):
            return
        if self._tarefa is not None and self._tarefa.ativa:
            self._tarefa.cancelar()
        pedidos, nota = self._trechos()
        self._nota = nota
        o = self.opcoes
        parametros = o.parametros
        itens = []
        for traco, identidade, unidade, trecho in pedidos:
            chave = ("espectro", identidade, trecho.inicio, trecho.fim, trecho.ruins_dentro, parametros)
            itens.append((traco, unidade, trecho, chave, (chave, o.escala, self._n_picos(), o.harmonicos)))
        faltam = [item for item in itens if item[3] not in self.memoria or item[4] not in self.memoria]
        if not faltam:
            if self._esqueleto is not None:
                self._esqueleto.terminar()  # a conta de antes, cancelada, não vai terminar
            self._mostrar_resultados(o, itens, {}, {}, {})
            return
        prontos = {item[3]: self.memoria.obter(item[3]) for item in faltam}
        n_picos = self._n_picos()
        grande = sum(item[2].n_amostras for item in faltam) > AMOSTRAS_PARA_MOSTRAR_A_TAREFA

        def calcular(progresso, cancelado):
            espectros, desenhos, falhas = {}, {}, {}
            for k, (_traco, _unidade, trecho, chave, chave_do_desenho) in enumerate(faltam):
                if cancelado():
                    raise api.Cancelado()
                espectro = prontos.get(chave)
                if espectro is None:
                    try:
                        espectro = esp.espectro_do_trecho(
                            trecho,
                            parametros,
                            cancelado=cancelado,
                            progresso=lambda f, k=k: progresso((k + f) / len(faltam)),
                        )
                    except esp.AguardandoMaterializacao:
                        falhas[chave_do_desenho] = (True, "")
                        continue
                    except api.ErroSHAN as e:
                        falhas[chave_do_desenho] = (False, str(e))
                        continue
                    espectros[chave] = espectro
                desenhos[chave_do_desenho] = esp.preparar_desenho(espectro, o.escala, n_picos, o.harmonicos)
                if grande:
                    soltar_paginas(trecho.captura.amostras)
            return o, itens, espectros, desenhos, falhas

        self._tarefa = self.tarefas.iniciar(
            self.tr("Espectro de {}").format(self.vista.nome),
            calcular,
            f"espectro-{self.vista.id}",
            mostrar=grande,
            ao_terminar=self._terminou,
        )
        if not self.resultados:  # MOV-07: só no primeiro espectro; um recálculo mantém o de antes
            if self._esqueleto is None:
                self._esqueleto = EsqueletoAdiado(self.grafico)
            self._esqueleto.comecar()

    def _terminou(self: VistaDeEspectro, tarefa) -> None:
        if tarefa is not self._tarefa or not isValid(self):
            return
        self._tarefa = None
        if self._esqueleto is not None:
            self._esqueleto.terminar()
        if tarefa.estado == "concluida":
            self._mostrar_resultados(*tarefa.resultado)
        elif tarefa.estado == "falhou":
            self.info.setText(tarefa.erro)

    def _mostrar_resultados(self: VistaDeEspectro, opcoes, itens, espectros, desenhos, falhas) -> None:
        """Guarda o que acabou de ser calculado (um espectro de 6 M bins tem ~100 MB: ``servicos/memoria.py`` cuida do
        teto), marca o que está à vista e desenha."""
        self.memoria.usar(id(self), [chave for item in itens for chave in item[3:5]])
        for chave, valor in (*espectros.items(), *desenhos.items()):
            self.memoria.guardar(chave, valor)
        resultados = []
        for traco, unidade, trecho, chave, chave_do_desenho in itens:
            desenho = self.memoria.obter(chave_do_desenho)
            if desenho is not None:
                espectro = self.memoria.obter(chave)
                resultados.append(ResultadoDoTraco(traco, espectro, desenho, unidade=unidade, trecho=trecho))
            else:
                aguardando, erro = falhas.get(chave_do_desenho, (False, ""))
                resultados.append(
                    ResultadoDoTraco(traco, erro=erro, aguardando=aguardando, unidade=unidade, trecho=trecho)
                )
        if opcoes.diferenca and opcoes.escala != "rms" and sum(r.desenho is not None for r in resultados) > 1:
            # Comparar: os outros menos o primeiro (os espectros e os números da tabela continuam os de cada um).
            diferencas = esp.em_diferenca([r.desenho for r in resultados])
            resultados = [
                ResultadoDoTraco(r.traco, r.espectro, d, r.erro, r.aguardando, r.unidade, r.trecho)
                for r, d in zip(resultados, diferencas)
            ]
        self.opcoes_calculadas, self.resultados = opcoes, resultados
        self._desenhar()
        self.calculado.emit()

    def _resultado_da_referencia(self: VistaDeEspectro) -> ResultadoDoTraco | None:
        """O resultado do traço que o eixo Y mostra (graficos/escalas.py), ou o primeiro com espectro."""
        com_espectro = [r for r in self.resultados if r.espectro is not None]
        referencia = self.escalas.referencia
        return next((r for r in com_espectro if r.traco is referencia), com_espectro[0] if com_espectro else None)
