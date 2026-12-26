"""Os comandos de desfazer (docs/gui-plan.md, 8.4): **toda edição do projeto é um destes**, empilhado na pilha do
projeto (``projeto.pilha.push(comando)``). O ``push`` já executa o comando; o desfazer o reverte.

**Validação antes de empilhar:** cada comando calcula o estado novo no construtor. Uma mudança inválida levanta
``ReceitaInvalida`` (ou ``ValueError``) ali, antes do ``push``, e a pilha não recebe nada pela metade.

**Os textos** ("Mudar a cor de V_A", "Remover 3 traços") aparecem na dica do desfazer e, depois, no histórico.

**Sem comandos filhos do Qt** (``QUndoCommand(parent=...)``): o Python não segura o filho, e o Qt chamaria um objeto
já recolhido (o processo caiu assim num teste). Um comando de vários passos guarda os passos ele mesmo
(``RemoverFonte``).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace

from PySide6.QtGui import QUndoCommand

from .. import idioma
from ..dados.figura import Figura
from ..dados.projeto import ModeloDeCaptura
from ..dados.receita import ReceitaDoTraco
from ..dados.recorte import TrechoRecortado, painel_repartido, receita_da_parte
from .objetos import FonteDoProjeto, Projeto, Traco, Vista, novo_id
from .persistencia import descrever_vista

ID_MUDAR_TRACOS = 1001
"""O ``id()`` das mudanças que se juntam (arrastar um valor gera uma mudança por passo; o desfazer volta tudo)."""
ID_MUDAR_FIGURA = 1002

_CAMPOS = {
    "nome": idioma.N_("Mudar o nome de {}"),
    "cor": idioma.N_("Mudar a cor de {}"),
    "aparencia": idioma.N_("Mudar a aparência de {}"),
    "ganho": idioma.N_("Mudar o ganho de {}"),
    "offset": idioma.N_("Mudar o offset de {}"),
    "deslocamento_s": idioma.N_("Mudar o deslocamento no tempo de {}"),
    "faixa": idioma.N_("Mudar a faixa de {}"),
    "unidade": idioma.N_("Mudar a unidade de {}"),
}
"""O texto do desfazer de cada campo do traço (no idioma da interface, pelo :func:`idioma.t`)."""

_t = idioma.t


def _quais(tracos) -> str:
    return tracos[0].nome if len(tracos) == 1 else _t("{} traços").format(len(tracos))


class AdicionarTraco(QUndoCommand):
    """Põe ``traco`` na ``vista`` (no fim, ou em ``indice``)."""

    def __init__(self, vista: Vista, traco: Traco, indice: int | None = None):
        super().__init__(_t("Adicionar {}").format(traco.nome))
        if traco in vista.tracos:
            raise ValueError(f"{traco!r} já está na vista {vista.nome!r}")
        self.vista, self.traco, self.indice = vista, traco, indice

    def redo(self) -> None:
        self.indice = self.vista._inserir(self.traco, self.indice)

    def undo(self) -> None:
        self.vista._retirar(self.traco)


class _Remocao:
    """Tirar traços de uma vista e devolvê-los, cada um na posição de antes. Um passo dentro de um comando (não é
    um ``QUndoCommand``: o comando que o usa o guarda e o chama)."""

    def __init__(self, vista: Vista, tracos):
        fora = [t for t in tracos if t not in vista.tracos]
        if fora:
            raise ValueError(f"{fora[0]!r} não está na vista {vista.nome!r}")
        self.vista = vista
        # Na ordem da vista: o desfazer reinsere do primeiro ao último, e cada um volta à sua posição.
        self.posicoes = sorted(((vista.indice(t), t) for t in tracos), key=lambda par: par[0])

    def fazer(self) -> None:
        for _, traco in reversed(self.posicoes):
            self.vista._retirar(traco)

    def desfazer(self) -> None:
        for indice, traco in self.posicoes:
            self.vista._inserir(traco, indice)


def _remocoes(projeto: Projeto, sai: Callable[[ReceitaDoTraco], bool]) -> list[_Remocao]:
    """Os traços que ``sai`` (receita -> bool) escolhe, em todas as vistas."""
    por_vista = [(v, [t for t in v.tracos if sai(t.receita)]) for v in projeto.vistas]
    return [_Remocao(vista, tracos) for vista, tracos in por_vista if tracos]


class RemoverTracos(QUndoCommand):
    """Tira ``tracos`` da ``vista``; o desfazer os põe de volta, cada um na posição de antes."""

    def __init__(self, vista: Vista, tracos):
        tracos = list(dict.fromkeys(tracos))
        if not tracos:
            raise ValueError("nenhum traço para remover")
        remocao = _Remocao(vista, tracos)
        super().__init__(_t("Remover {}").format(_quais(tracos)))
        self.vista, self.remocao = vista, remocao

    def redo(self) -> None:
        self.remocao.fazer()

    def undo(self) -> None:
        self.remocao.desfazer()


class MudarTracos(QUndoCommand):
    """Muda campos da receita de um ou mais traços, como um passo só de desfazer:
    ``MudarTracos([a, b], cor=2)``. Com ``juntar``, mudanças seguidas dos mesmos campos nos mesmos traços viram uma
    (arrastar o ganho não enche a pilha). ``juntar`` pode ser ``True`` ou uma marca (qualquer objeto): com a marca,
    só se juntam as do mesmo gesto, e dois arrastos seguidos do mesmo traço ficam em dois passos de desfazer.
    ``texto`` troca o texto automático ("Mover V_A").

    Com uma mudança diferente para cada traço, ``tracos`` é o dicionário ``{traço: {campo: valor}}`` e não vêm
    ``mudancas``: trocar a unidade converte o ganho e o offset de cada um, que podem diferir."""

    def __init__(self, tracos, *, juntar: object = False, texto: str | None = None, **mudancas):
        if isinstance(tracos, Mapping):
            if mudancas:
                raise ValueError("com uma mudança para cada traço, as mudanças vão no dicionário")
            de_cada = {t: dict(m) for t, m in tracos.items()}
        else:
            de_cada = {t: mudancas for t in dict.fromkeys(tracos)}
        if not de_cada or not all(de_cada.values()):
            raise ValueError("diga quais traços e o que muda")
        tracos = list(de_cada)
        antes = [t.receita for t in tracos]
        depois = [r.com(**de_cada[t]) for t, r in zip(tracos, antes)]  # valida aqui, antes do push
        juntas: dict = {}
        for m in de_cada.values():
            juntas.update(m)
        super().__init__(texto or self._texto(tracos, antes, depois, juntas))
        self.tracos, self.antes, self.depois = tracos, antes, depois
        self.campos = frozenset(juntas)
        self.juntar = juntar

    @staticmethod
    def _texto(tracos, antes, depois, mudancas: dict) -> str:
        if set(mudancas) == {"visivel"}:
            return _t("Mostrar {}" if mudancas["visivel"] else "Esconder {}").format(_quais(tracos))
        if len(mudancas) == 1 and next(iter(mudancas)) in _CAMPOS:
            campo = next(iter(mudancas))
            if campo == "nome" and len(tracos) == 1:
                return _t("Renomear {} para {}").format(antes[0].nome, depois[0].nome)
            return _t(_CAMPOS[campo]).format(_quais(tracos))
        return _t("Mudar {}").format(_quais(tracos))

    def id(self) -> int:
        return ID_MUDAR_TRACOS if self.juntar else -1

    @property
    def muda_algo(self) -> bool:
        """Se o comando muda alguma receita (um gesto parado não precisa entrar na pilha)."""
        return any(a != d for a, d in zip(self.antes, self.depois))

    def mergeWith(self, outro: QUndoCommand) -> bool:
        if not (
            isinstance(outro, MudarTracos)
            and outro.juntar
            and outro.juntar == self.juntar
            and outro.campos == self.campos
            and outro.tracos == self.tracos
        ):
            return False
        self.depois = outro.depois
        return True

    def redo(self) -> None:
        for traco, receita in zip(self.tracos, self.depois):
            traco._definir(receita)

    def undo(self) -> None:
        for traco, receita in zip(self.tracos, self.antes):
            traco._definir(receita)


class AdicionarVista(QUndoCommand):
    def __init__(self, projeto: Projeto, vista: Vista, indice: int | None = None):
        super().__init__(_t("Nova vista {}").format(vista.nome))
        if vista in projeto.vistas:
            raise ValueError(f"{vista!r} já está no projeto")
        self.projeto, self.vista, self.indice = projeto, vista, indice

    def redo(self) -> None:
        self.indice = self.projeto._inserir_vista(self.vista, self.indice)

    def undo(self) -> None:
        self.projeto._retirar_vista(self.vista)


class MoverVista(QUndoCommand):
    """A vista noutra posição entre as abas (o arrasto da aba)."""

    def __init__(self, projeto: Projeto, vista: Vista, indice: int, de: int | None = None):
        super().__init__(_t("Mover a aba {}").format(vista.nome))
        self.projeto, self.vista, self.indice = projeto, vista, indice
        self.de = projeto.vistas.index(vista) if de is None else de

    def redo(self) -> None:
        self.projeto._mover_vista(self.vista, self.indice)

    def undo(self) -> None:
        self.projeto._mover_vista(self.vista, self.de)


class RemoverVista(QUndoCommand):
    """Tira a vista do projeto, com os traços dentro dela (o desfazer a devolve inteira, no mesmo lugar). Os painéis
    de figura ligados a ela ficam congelados com o que ela mostrava (a cópia dela e a ``janela``, a faixa do x que ela
    exibia): a figura não perde o painel, e o projeto continua válido; o desfazer os religa."""

    def __init__(self, projeto: Projeto, vista: Vista, janela: tuple[float, float] | None = None):
        super().__init__(_t("Fechar a vista {}").format(vista.nome))
        self.projeto, self.vista = projeto, vista
        self.indice = projeto.vistas.index(vista)
        copia = descrever_vista(vista)
        self.figuras = _trocas_de_figuras(
            projeto,
            lambda p: (
                replace(p, congelado=copia, limites_x=p.limites_x or janela)
                if p.vista == vista.id and p.congelado is None
                else p
            ),
        )

    def redo(self) -> None:
        _trocar(self.projeto, self.figuras, desfazer=False)
        self.indice = self.projeto._retirar_vista(self.vista)

    def undo(self) -> None:
        self.projeto._inserir_vista(self.vista, self.indice)
        _trocar(self.projeto, self.figuras, desfazer=True)


class RenomearVista(QUndoCommand):
    def __init__(self, vista: Vista, nome: str):
        nome = nome.strip()
        if not nome:
            raise ValueError("o nome da vista não pode ficar vazio")
        super().__init__(_t("Renomear a vista {} para {}").format(vista.nome, nome))
        self.vista, self.antes, self.depois = vista, vista.nome, nome

    def redo(self) -> None:
        self.vista._definir_nome(self.depois)

    def undo(self) -> None:
        self.vista._definir_nome(self.antes)


class MudarOpcoesDaVista(QUndoCommand):
    """Troca as opções de uma vista de espectro (a escala, o método, o trecho...). Com ``juntar``, mudanças seguidas
    da mesma vista viram um passo só (arrastar a resolução não enche a pilha)."""

    ID = 4101

    def __init__(self, vista: Vista, opcoes, *, texto: str | None = None, juntar: bool = False):
        super().__init__(texto or _t("Opções do espectro {}").format(vista.nome))
        self.vista, self.antes, self.depois, self.juntar = vista, vista.opcoes, opcoes, juntar

    def id(self) -> int:
        return self.ID if self.juntar else -1

    def mergeWith(self, outro) -> bool:
        if not isinstance(outro, MudarOpcoesDaVista) or outro.vista is not self.vista:
            return False
        self.depois = outro.depois
        return True

    def redo(self) -> None:
        self.vista._definir_opcoes(self.depois)

    def undo(self) -> None:
        self.vista._definir_opcoes(self.antes)


class MudarAnotacoes(QUndoCommand):
    """Troca as anotações de uma vista (pôr, mudar, tirar uma: a lista inteira, de uma vez). Com ``juntar``, as
    mudanças seguidas da mesma vista viram um passo só (arrastar uma região)."""

    ID = 4102

    def __init__(self, vista: Vista, anotacoes, *, texto: str, juntar: bool = False):
        super().__init__(texto)
        self.vista, self.antes, self.depois, self.juntar = vista, vista.anotacoes, tuple(anotacoes), juntar

    def id(self) -> int:
        return self.ID if self.juntar else -1

    def mergeWith(self, outro) -> bool:
        if not isinstance(outro, MudarAnotacoes) or outro.vista is not self.vista or not outro.juntar:
            return False
        self.depois = outro.depois
        return True

    def redo(self) -> None:
        self.vista._definir_anotacoes(self.depois)

    def undo(self) -> None:
        self.vista._definir_anotacoes(self.antes)


class AdicionarFonte(QUndoCommand):
    """Põe uma captura aberta no projeto. Plotar os canais é outro passo (``AdicionarTraco``)."""

    def __init__(self, projeto: Projeto, fonte: FonteDoProjeto):
        super().__init__(_t("Abrir {}").format(fonte.nome))
        if any(f.id == fonte.id for f in projeto.fontes):
            raise ValueError(f"a fonte {fonte.id!r} já está no projeto")
        self.projeto, self.fonte, self.indice = projeto, fonte, None

    def redo(self) -> None:
        self.indice = self.projeto._inserir_fonte(self.fonte, self.indice)

    def undo(self) -> None:
        self.projeto._retirar_fonte(self.fonte)


class TrocarFonte(QUndoCommand):
    """Troca uma fonte por outra com o mesmo id, no mesmo lugar: a captura ausente localizada (ou reextraída do
    pacote) volta, e os traços dela voltam a ter dados. Desfazer a deixa ausente de novo."""

    def __init__(self, projeto: Projeto, antiga: FonteDoProjeto, nova: FonteDoProjeto, texto: str = ""):
        super().__init__(texto or _t("Localizar {}").format(nova.nome))
        if antiga.id != nova.id:
            raise ValueError("a fonte nova precisa do id da antiga (os traços apontam para ele)")
        self.projeto, self.antiga, self.nova = projeto, antiga, nova

    def _trocar(self, sai: FonteDoProjeto, entra: FonteDoProjeto) -> None:
        indice = self.projeto._retirar_fonte(sai)
        self.projeto._inserir_fonte(entra, indice)
        self.projeto._fonte_voltou(entra.id)

    def redo(self) -> None:
        self._trocar(self.antiga, self.nova)

    def undo(self) -> None:
        self._trocar(self.nova, self.antiga)


class Recortar(QUndoCommand):
    """A captura ``antiga`` dá lugar a um trecho dela (``nova``, já gravada e aberta): os traços passam para a nova, e o
    tempo das vistas anda junto (``dados/recorte.py``). O Desfazer volta à captura inteira, com o que saiu.

    Quem desenha ouve o ``Projeto.tempoAndou`` para andar com a janela e os cursores, que não são do modelo."""

    def __init__(
        self,
        projeto: Projeto,
        antiga: FonteDoProjeto,
        nova: FonteDoProjeto,
        trecho: TrechoRecortado,
        *,
        janelas: Mapping[str, tuple[float, float]] | None = None,
        texto: str = "",
    ):
        super().__init__(texto or _t("Recortar {}").format(antiga.nome))
        if (trecho.de, trecho.para) != (antiga.id, nova.id):
            raise ValueError("o trecho recortado é de outra captura")
        self.projeto, self.antiga, self.nova, self.trecho = projeto, antiga, nova, trecho
        nova.ruins = trecho.ruins(antiga.ruins)
        self.janelas = dict(janelas or {})  # por vista, a janela de tempo que o Desfazer mostra (a de antes da edição)
        self.andares = {
            v.id: trecho.andar(t.receita.fonte for t in v.tracos) for v in projeto.vistas if v.tipo == "tempo"
        }
        self.tracos: list[tuple[Traco, ReceitaDoTraco, ReceitaDoTraco]] = []
        self.anotacoes: list[tuple[Vista, tuple, tuple]] = []
        self.remocoes = _remocoes(projeto, trecho.sai)  # os traços dos canais que não ficaram
        for vista in projeto.vistas:
            andar = self.andares.get(vista.id, 0.0)
            self.tracos += [
                (t, t.receita, trecho.receita(t.receita, andar))
                for t in vista.tracos
                if t.receita.fonte == antiga.id and not trecho.sai(t.receita)
            ]
            if andar:
                self.anotacoes.append((vista, vista.anotacoes, trecho.anotacoes(vista.anotacoes, andar)))
        salvas = {v.id: descrever_vista(v) for v in projeto.vistas}
        self.figuras = _trocas_de_figuras(projeto, lambda p: trecho.painel(p, salvas, self.andares))

    def esquecer_o_original(self, ausente: FonteDoProjeto) -> None:
        """O arquivo da captura inteira foi para a lixeira: o Desfazer a devolve como ausente (localizável), e nada mais
        segura os dados dela."""
        if ausente.id != self.antiga.id:
            raise ValueError("a ausente precisa do id da captura que saiu")
        self.antiga = ausente

    def _trocar(self, sai: FonteDoProjeto, entra: FonteDoProjeto, *, desfazer: bool) -> None:
        indice = self.projeto.fontes.index(sai)
        self.projeto._inserir_fonte(entra, indice)
        if not desfazer:
            for remocao in self.remocoes:
                remocao.fazer()
        for traco, antes, depois in self.tracos:
            traco._definir(antes if desfazer else depois)
        if desfazer:
            for remocao in reversed(self.remocoes):
                remocao.desfazer()
        for vista, antes, depois in self.anotacoes:
            vista._definir_anotacoes(antes if desfazer else depois)
        _trocar(self.projeto, self.figuras, desfazer=desfazer)
        self.projeto._retirar_fonte(sai)
        for vista in self.projeto.vistas:
            if andar := self.andares.get(vista.id):
                self.projeto.tempoAndou.emit(vista, -andar if desfazer else andar, None if desfazer else self.trecho)

    def redo(self) -> None:
        self._trocar(self.antiga, self.nova, desfazer=False)

    def undo(self) -> None:
        self._trocar(self.nova, self.antiga, desfazer=True)
        for vista in self.projeto.vistas:
            if janela := self.janelas.get(vista.id):
                self.projeto.janelaPedida.emit(vista, *janela)


class Repartir(QUndoCommand):
    """A captura ``antiga`` dá lugar a ``partes`` dela: ``(a captura nova, já gravada e aberta, o trecho)``, na ordem do
    tempo (``dados/recorte.py``). O tempo das vistas fica: cada traço vira um por parte, no instante de antes. Os das
    partes seguintes vão para o fim da vista, e a posição dos outros (a que as vistas ligadas guardam) não muda."""

    def __init__(
        self,
        projeto: Projeto,
        antiga: FonteDoProjeto,
        partes: Sequence[tuple[FonteDoProjeto, TrechoRecortado]],
        texto: str = "",
    ):
        super().__init__(texto or _t("Dividir {}").format(antiga.nome))
        if not partes or any((t.de, t.para) != (antiga.id, f.id) for f, t in partes):
            raise ValueError("as partes são de outra captura")
        self.projeto, self.antiga, self.novas = projeto, antiga, [f for f, _ in partes]
        trechos = [t for _, t in partes]
        for nova, trecho in partes:
            nova.ruins = trecho.ruins(antiga.ruins)
        dela = projeto.tracos_da_fonte(antiga.id)
        self.tracos = [(t, t.receita, trechos[0].receita(t.receita, 0.0)) for _v, t in dela]
        self.novos = [
            (vista, Traco(receita_da_parte(t.receita, trecho, i)))
            for i, trecho in enumerate(trechos[1:], 2)
            for vista, t in dela
        ]
        self.figuras = _trocas_de_figuras(projeto, lambda p: painel_repartido(p, trechos, novo_id))

    def redo(self) -> None:
        indice = self.projeto.fontes.index(self.antiga)
        for i, nova in enumerate(self.novas):
            self.projeto._inserir_fonte(nova, indice + i)
        for traco, _antes, depois in self.tracos:
            traco._definir(depois)
        for vista, traco in self.novos:
            vista._inserir(traco)
        _trocar(self.projeto, self.figuras, desfazer=False)
        self.projeto._retirar_fonte(self.antiga)

    def undo(self) -> None:
        self.projeto._inserir_fonte(self.antiga, self.projeto.fontes.index(self.novas[0]))
        for vista, traco in reversed(self.novos):
            vista._retirar(traco)
        for traco, antes, _depois in self.tracos:
            traco._definir(antes)
        _trocar(self.projeto, self.figuras, desfazer=True)
        for nova in self.novas:
            self.projeto._retirar_fonte(nova)


class MarcarTrechosRuins(QUndoCommand):
    """Os trechos ruins de cada captura de ``novos``: ``(a fonte, os trechos dela)``, em s do começo da captura."""

    def __init__(
        self, projeto: Projeto, novos: Sequence[tuple[FonteDoProjeto, tuple[tuple[float, float], ...]]], texto: str
    ):
        super().__init__(texto)
        self.projeto, self.mudancas = projeto, [(fonte, fonte.ruins, ruins) for fonte, ruins in novos]

    def redo(self) -> None:
        for fonte, _antes, depois in self.mudancas:
            self.projeto._definir_ruins(fonte, depois)

    def undo(self) -> None:
        for fonte, antes, _depois in self.mudancas:
            self.projeto._definir_ruins(fonte, antes)


class RemoverFonte(QUndoCommand):
    """Fecha uma captura: tira os traços dela de todas as vistas e depois a fonte. Um passo só de desfazer, que
    devolve tudo no lugar.

    Os passos ficam no próprio comando, não como comandos filhos do Qt: um filho criado só com ``parent=`` não tem
    quem segure o lado Python dele, e o Qt chamaria um objeto já recolhido."""

    def __init__(self, projeto: Projeto, fonte: FonteDoProjeto):
        remocoes = _remocoes(projeto, lambda receita: receita.fonte == fonte.id)
        super().__init__(_t("Fechar {}").format(fonte.nome))
        self.projeto, self.fonte, self.remocoes = projeto, fonte, remocoes
        self.indice = projeto.fontes.index(fonte)
        # Os painéis congelados guardam os traços dela na cópia: eles saem dali também (o projeto salvo não pode
        # apontar para uma captura que não está nele).
        self.figuras = _trocas_de_figuras(
            projeto,
            lambda p: (
                replace(
                    p,
                    congelado=replace(
                        p.congelado, tracos=tuple(t for t in p.congelado.tracos if t.receita.fonte != fonte.id)
                    ),
                )
                if p.congelado is not None and any(t.receita.fonte == fonte.id for t in p.congelado.tracos)
                else p
            ),
        )

    def redo(self) -> None:
        for remocao in self.remocoes:
            remocao.fazer()
        _trocar(self.projeto, self.figuras, desfazer=False)
        self.indice = self.projeto._retirar_fonte(self.fonte)

    def undo(self) -> None:
        self.projeto._inserir_fonte(self.fonte, self.indice)
        _trocar(self.projeto, self.figuras, desfazer=True)
        for remocao in reversed(self.remocoes):
            remocao.desfazer()


class GuardarModeloDeCaptura(QUndoCommand):
    """Guarda o formulário da captura com um nome (no lugar do de mesmo nome, se houver: o desfazer o devolve)."""

    def __init__(self, projeto: Projeto, modelo: ModeloDeCaptura):
        if not modelo.nome.strip():
            raise ValueError("o modelo de captura precisa de um nome")
        self.anterior = projeto.modelo_de_captura(modelo.nome)
        super().__init__(_t("Atualizar o modelo {}" if self.anterior else "Guardar o modelo {}").format(modelo.nome))
        self.projeto, self.modelo = projeto, modelo
        self.indice: int | None = None

    def redo(self) -> None:
        self.projeto._por_modelo(self.modelo)

    def undo(self) -> None:
        if self.anterior is not None:
            self.projeto._por_modelo(self.anterior)
        else:
            self.projeto._tirar_modelo(self.modelo.nome)


class ApagarModeloDeCaptura(QUndoCommand):
    def __init__(self, projeto: Projeto, nome: str):
        modelo = projeto.modelo_de_captura(nome)
        if modelo is None:
            raise ValueError(f"o projeto não tem o modelo de captura {nome!r}")
        super().__init__(_t("Apagar o modelo {}").format(nome))
        self.projeto, self.modelo = projeto, modelo
        self.indice = 0

    def redo(self) -> None:
        self.indice = self.projeto._tirar_modelo(self.modelo.nome)

    def undo(self) -> None:
        self.projeto._por_modelo(self.modelo, self.indice)


# ------------------------------------------------------------------ as figuras (a área Figuras, F5.3)


def _trocas_de_figuras(projeto: Projeto, mudar_painel) -> list[tuple[Figura, Figura]]:
    """As figuras que ``mudar_painel`` (painel -> painel) muda: ``(antes, depois)`` de cada uma."""
    trocas = []
    for figura in projeto.figuras:
        paineis = tuple(mudar_painel(p) for p in figura.paineis)
        if paineis != figura.paineis:
            trocas.append((figura, figura.com(paineis=paineis)))
    return trocas


def _trocar(projeto: Projeto, trocas: list[tuple[Figura, Figura]], *, desfazer: bool) -> None:
    for antes, depois in trocas:
        projeto._por_figura(antes if desfazer else depois)


def _conferir_as_vistas(projeto: Projeto, figura: Figura) -> None:
    """Uma figura só entra no projeto com os painéis ligados a vistas que estão nele (como o arquivo exige)."""
    soltas = figura.vistas_ligadas() - {v.id for v in projeto.vistas}
    if soltas:
        raise ValueError(
            f"a figura {figura.nome!r} aponta para uma vista que não está no projeto: {', '.join(sorted(soltas))}"
        )


class AdicionarFigura(QUndoCommand):
    def __init__(self, projeto: Projeto, figura: Figura, indice: int | None = None):
        if any(f.id == figura.id for f in projeto.figuras):
            raise ValueError(f"a figura {figura.id!r} já está no projeto")
        _conferir_as_vistas(projeto, figura)
        super().__init__(_t("Nova figura {}").format(figura.nome))
        self.projeto, self.figura, self.indice = projeto, figura, indice

    def redo(self) -> None:
        self.projeto._por_figura(self.figura, self.indice)

    def undo(self) -> None:
        self.indice = self.projeto._tirar_figura(self.figura.id)


class MoverFigura(QUndoCommand):
    """A figura noutra posição na lista das figuras (o arrasto)."""

    def __init__(self, projeto: Projeto, id: str, indice: int):
        super().__init__(_t("Mover a figura {}").format(projeto.figura(id).nome))
        self.projeto, self.id_da_figura, self.indice = projeto, id, indice
        self.de = [f.id for f in projeto.figuras].index(id)

    def redo(self) -> None:
        self.projeto._mover_figura(self.id_da_figura, self.indice)

    def undo(self) -> None:
        self.projeto._mover_figura(self.id_da_figura, self.de)


class RemoverFigura(QUndoCommand):
    def __init__(self, projeto: Projeto, id: str):
        self.figura = projeto.figura(id)
        super().__init__(_t("Apagar a figura {}").format(self.figura.nome))
        self.projeto, self.indice = projeto, 0

    def redo(self) -> None:
        self.indice = self.projeto._tirar_figura(self.figura.id)

    def undo(self) -> None:
        self.projeto._por_figura(self.figura, self.indice)


class MudarFigura(QUndoCommand):
    """Toda edição de uma figura (o nome, a página, a grade, um painel): a figura de mesmo id trocada por ``nova``.
    Com ``juntar``, mudanças seguidas da mesma figura viram um passo só (girar a altura não enche a pilha). Uma
    ``nova`` igual à de agora não vira passo nenhum."""

    def __init__(self, projeto: Projeto, nova: Figura, texto: str, *, juntar: bool = False):
        self.antes = projeto.figura(nova.id)
        _conferir_as_vistas(projeto, nova)
        super().__init__(f"{texto} ({nova.nome})")
        self.projeto, self.depois, self.juntar = projeto, nova, juntar
        self.setObsolete(nova == self.antes)

    def id(self) -> int:
        return ID_MUDAR_FIGURA if self.juntar else -1

    def mergeWith(self, outro: QUndoCommand) -> bool:
        if not (
            isinstance(outro, MudarFigura)
            and outro.juntar
            and outro.projeto is self.projeto
            and outro.depois.id == self.depois.id
            and outro.text() == self.text()
        ):
            return False
        self.depois = outro.depois
        self.setObsolete(self.depois == self.antes)
        return True

    def redo(self) -> None:
        self.projeto._por_figura(self.depois)

    def undo(self) -> None:
        self.projeto._por_figura(self.antes)
