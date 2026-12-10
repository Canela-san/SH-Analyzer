"""A gravação das edições dos dados (DAD-01 e DAD-02): os trechos pedidos viram arquivos numa tarefa, e cada um volta aberto,
com as pirâmides e os traços transformados prontos. Quem pediu (``recortar.py``, ``outras_edicoes.py``) os põe no projeto num
passo só de desfazer, e a troca na tela é num quadro.

O original só é lido: a gravação é a da ``api.recortar_captura``, que relê e confere o arquivo novo."""

from __future__ import annotations

import os
from collections.abc import Callable, Container, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import supraharmonicos.api as api
from PySide6.QtCore import QCoreApplication

from ... import preferencias
from ...componentes.primeiros_passos import e_o_exemplo
from ...dados.cadeia import Cadeia
from ...dados.captura import Fonte, abrir_fonte
from ...dados.piramide import threads_da_construcao
from ...dados.recorte import nome_do_recorte
from ...modelo.objetos import FonteDoProjeto, Projeto
from ...servicos.materializar import TransformadoPronto


@dataclass(frozen=True)
class PedidoDeRecorte:
    fonte: FonteDoProjeto
    plano: api.PlanoDoRecorte
    destino: Path
    para_a_lixeira: bool = False

    @property
    def canais(self) -> tuple[int, ...]:
        return self.plano.canais

    def escrever(self, captura: api.Captura, **opcoes) -> Path:
        return api.recortar_captura(captura, self.plano, self.destino, **opcoes)


class Pedido(Protocol):
    """O que a gravação precisa saber: a captura, os canais que ficam e como escrever o arquivo novo."""

    @property
    def fonte(self) -> FonteDoProjeto: ...

    @property
    def canais(self) -> tuple[int, ...]: ...

    def escrever(self, captura: api.Captura, **opcoes) -> Path: ...


def pasta_do_novo(area, fonte: FonteDoProjeto) -> Path:
    """A pasta dos arquivos que saem da captura: a do original, ou a de trabalho, se ali não se grava."""
    original = fonte.caminho
    pasta = Path(fonte.pacote[0]).parent if fonte.pacote is not None else original.parent
    if e_o_exemplo(original) or not os.access(pasta, os.W_OK):
        pasta = Path(area.janela.controle._pasta_inicial())
    return pasta


def destino_sugerido(area, fonte: FonteDoProjeto, plano: api.PlanoDoRecorte, ocupados: Container[Path] = ()) -> Path:
    """O arquivo do recorte: ao lado do original, ou na pasta de trabalho, se ali não se grava."""
    origem = pasta_do_novo(area, fonte) / fonte.caminho.name
    return nome_do_recorte(origem, plano.inicio_s, plano.fim_s, plano.extensao, ocupados)


def captura_da(fonte: FonteDoProjeto) -> api.Captura:
    assert fonte.fonte is not None  # só as abertas chegam aqui
    return fonte.fonte.captura


@dataclass(frozen=True)
class Pronta:
    """O que a tarefa entrega de cada pedido: a captura nova aberta, as pirâmides dela e os traços já transformados."""

    fonte: Fonte
    piramides: list
    transformados: list[TransformadoPronto]

    def no_projeto(self, area) -> FonteDoProjeto:
        """A fonte para o projeto, com tudo o que já está pronto."""
        nova = FonteDoProjeto(self.fonte)
        nova.piramides = self.piramides
        for transformado in self.transformados:
            area.janela.materializacoes.adotar(nova, transformado)
        return nova


def gravar(area, nome: str, pedidos: Sequence[Pedido], ao_terminar: Callable):
    """Grava os ``pedidos`` numa tarefa; o resultado dela é uma lista de :class:`Pronta`, na ordem. Devolve a tarefa."""
    sondas, versao = preferencias.pasta("sondas"), QCoreApplication.applicationVersion() or "dev"
    fontes, transformacoes = area.janela.servico_de_fontes, area.janela.materializacoes
    piramides = fontes.cache
    fazer = [(p, captura_da(p.fonte), transformacoes_da(area.projeto, p)) for p in pedidos]

    def trabalho(progresso, cancelado):
        prontas = []
        for i, (pedido, captura, cadeias) in enumerate(fazer):

            def andou(fracao, i=i):
                progresso((i + fracao) / len(fazer))

            caminho = pedido.escrever(
                captura,
                aplicativo=versao,
                progresso=lambda f, andou=andou: andou(0.6 * f),
                cancelado=cancelado,
            )
            nova = abrir_fonte(caminho, sondas_dir=sondas)
            feitas = piramides.obter(
                nova.chave,
                nova.captura.amostras,
                len(nova.canais),
                progresso=lambda f, andou=andou: andou(0.6 + 0.2 * f),
                cancelado=cancelado,
                threads=lambda: threads_da_construcao(fontes.capturando()),  # a conta pesada do momento é esta
            )
            transformados = []
            for numero, cadeia in cadeias:
                try:
                    transformados.append(transformacoes.preparar(nova, numero, cadeia, cancelado=cancelado))
                except api.Cancelado:
                    raise
                except (api.ErroSHAN, OSError, ValueError):
                    continue  # a vista refaz a conta, e o chip do traço diz o erro
            prontas.append(Pronta(nova, feitas, transformados))
        return prontas

    return area.janela.tarefas.iniciar(nome, trabalho, "dados", pesada=True, ao_terminar=ao_terminar)


def transformacoes_da(projeto: Projeto, pedido: Pedido) -> list[tuple[int, Cadeia]]:
    """As cadeias ligadas dos traços da captura, nos canais que ficam, uma vez cada: ``(canal, cadeia)``."""
    receitas = [t.receita for _v, t in projeto.tracos_da_fonte(pedido.fonte.id)]
    pares = ((r.canal, Cadeia(r.cadeia.ligadas)) for r in receitas if r.canal in pedido.canais)
    return list(dict.fromkeys(par for par in pares if not par[1].vazia))
