"""As outras edições dos dados (DAD-02): tirar um trecho, dividir a captura, recortar todas as regiões marcadas de uma vez e
marcar um trecho como ruim.

* **Tirar** e **dividir** põem as partes no lugar da captura, cada uma na hora dela: o tempo da vista não anda, e o que saiu
  aparece como um vazio. As pontas nunca são coladas, porque a emenda quebraria a fase e inventaria supraharmônicos.
* **Um arquivo por região** grava um recorte de cada região das anotações, e a captura fica como está no projeto.
* **Marcar como ruim** (um conector solto, uma saturação) não grava nada: a marca fica no projeto, o gráfico a mostra
  hachurada, e as contas pulam o trecho (``supraharmonicos.trechos_ruins``).

Os arquivos saem numa tarefa (``gravar_edicoes.py``), e tudo entra no projeto num passo só de desfazer."""

from __future__ import annotations

from collections.abc import Callable, Sequence

import supraharmonicos.api as api

from ...componentes.toast import Toast, desfazer
from ...modelo.comandos import AdicionarFonte, MarcarTrechosRuins, Repartir
from ...modelo.objetos import FonteDoProjeto
from .gravar_edicoes import PedidoDeRecorte, captura_da, destino_sugerido, gravar
from .recortar import capturas_da_vista, duracao_da, no_tempo_da_captura, trecho_do_plano

FOLGA_DA_MARCA_S = 1e-9
"""A folga de cada lado ao tirar uma marca (s)."""
Pedidos = list[tuple[FonteDoProjeto, list[PedidoDeRecorte]]]
"""De cada captura, as partes dela, na ordem do tempo."""


def tirar_o_trecho(area, widget, a: float, b: float):
    """As capturas da vista ficam sem ``[a, b]``: o que vem antes e o que vem depois, cada parte na hora dela."""

    def partes(inicio: float, fim: float, duracao: float) -> list[tuple[float, float]]:
        return [(0.0, inicio), (fim, duracao)] if fim > inicio else []

    return _repartir(area, widget, a, b, partes, area.tr("Tirar um trecho de {}"), area.tr("O trecho saiu de {}"))


def dividir(area, widget, a: float, b: float):
    """As capturas da vista divididas em ``a`` e em ``b`` (um corte só, quando são o mesmo)."""

    def partes(inicio: float, fim: float, duracao: float) -> list[tuple[float, float]]:
        cortes = sorted({0.0, inicio, fim, duracao})
        return list(zip(cortes, cortes[1:], strict=False))

    return _repartir(area, widget, a, b, partes, area.tr("Dividir {}"), area.tr("A captura {} foi dividida"))


def _planejar(area, fonte: FonteDoProjeto, trechos, ocupados: set) -> list[PedidoDeRecorte]:
    """Os pedidos dos ``trechos`` (s, no tempo da captura) que têm amostras; levanta ``api.ErroSHAN`` se um não pode."""
    captura, pedidos = captura_da(fonte), []
    taxa = captura.canais[0].taxa_hz
    for de, ate in trechos:
        if round(ate * taxa) - round(de * taxa) < 2:
            continue
        plano = api.planejar_recorte(captura, de, ate)
        pedidos.append(PedidoDeRecorte(fonte, plano, destino_sugerido(area, fonte, plano, ocupados)))
        ocupados.add(pedidos[-1].destino)
    return pedidos


def _repartir(area, widget, a: float, b: float, partes: Callable, texto: str, aviso: str):
    grupos: Pedidos = []
    ocupados: set = set()
    motivo = area.tr("O trecho não tem amostras de nenhuma captura da vista")
    for fonte, traco in capturas_da_vista(widget):
        duracao = duracao_da(fonte)
        trechos = partes(*no_tempo_da_captura(widget, fonte, traco, a, b), duracao)
        if not trechos:
            continue
        try:
            pedidos = _planejar(area, fonte, trechos, ocupados)
        except api.ErroSHAN as erro:  # a única parte é a captura inteira: nada a dividir nela
            motivo = str(erro)[:1].upper() + str(erro)[1:]
            continue
        if pedidos:
            grupos.append((fonte, pedidos))
        else:
            motivo = area.tr("O trecho é a captura inteira: para tirá-la, feche a captura")
    if not grupos:
        Toast.mostrar(area.janela, motivo, "aviso")
        return None
    widget.edicao.abrir(False)
    nome = grupos[0][0].nome if len(grupos) == 1 else area.tr("{} capturas").format(len(grupos))

    def entrar(projeto, prontas) -> None:
        for (fonte, pedidos), dela in zip(grupos, prontas, strict=True):
            novas = [pronta.no_projeto(area) for pronta in dela]
            trechos = [trecho_do_plano(fonte, p.plano, n.id) for p, n in zip(pedidos, novas, strict=True)]
            projeto.pilha.push(
                Repartir(projeto, fonte, list(zip(novas, trechos, strict=True)), texto.format(fonte.nome))
            )

    return _gravar_e_entrar(area, texto.format(nome), grupos, entrar, aviso.format(nome))


def regioes_da_vista(widget) -> list[tuple[float, float]]:
    """As regiões das anotações à vista, no tempo da vista, em ordem e sem repetir."""
    regioes = {a.limites()[:2] for a in widget.vista.anotacoes if a.tipo == "regiao" and not a.oculta}
    return sorted((min(r), max(r)) for r in regioes)


def recortar_as_regioes(area, widget):
    """Um arquivo por região das anotações, de cada captura da vista; as capturas novas entram no projeto ao lado dela."""
    grupos: Pedidos = []
    ocupados: set = set()
    for fonte, traco in capturas_da_vista(widget):
        trechos = [no_tempo_da_captura(widget, fonte, traco, *r) for r in regioes_da_vista(widget)]
        try:
            pedidos = _planejar(area, fonte, trechos, ocupados)
        except api.ErroSHAN as erro:
            Toast.mostrar(area.janela, str(erro)[:1].upper() + str(erro)[1:], "aviso")
            return None
        if pedidos:
            grupos.append((fonte, pedidos))
    quantos = sum(len(pedidos) for _f, pedidos in grupos)
    if not quantos:
        texto = area.tr("Marque as regiões primeiro: a ferramenta Região das anotações (A) as desenha no gráfico")
        Toast.mostrar(area.janela, texto, "aviso")
        return None
    widget.edicao.abrir(False)

    def entrar(projeto, prontas) -> None:
        for pronta in (p for dela in prontas for p in dela):
            projeto.pilha.push(AdicionarFonte(projeto, pronta.no_projeto(area)))

    return _gravar_e_entrar(
        area,
        area.tr("Recortar {} regiões").format(quantos),
        grupos,
        entrar,
        area.tr("{} capturas novas no projeto, uma por região").format(quantos),
        sozinho=quantos == 1,
    )


def marcar_como_ruim(area, widget, a: float, b: float, ruim: bool = True) -> bool:
    """Marca ``[a, b]`` como ruim em cada captura da vista, ou tira a marca dele (``ruim`` falso). As amostras não mudam: são
    as contas que o pulam. Devolve se algo mudou."""
    novos, trechos = [], api.trechos_ruins
    for fonte, traco in capturas_da_vista(widget):
        de, ate = no_tempo_da_captura(widget, fonte, traco, a, b)
        if ruim:
            ruins = trechos.juntar([*fonte.ruins, (de, ate)])
        else:  # a folga: as bordas passaram pelo tempo da vista, e não pode sobrar um fio do trecho
            ruins = trechos.sem(fonte.ruins, de - FOLGA_DA_MARCA_S, ate + FOLGA_DA_MARCA_S)
        if ruins != fonte.ruins:
            novos.append((fonte, ruins))
    if not novos:
        texto = (
            area.tr("O trecho já está marcado como ruim") if ruim else area.tr("O trecho não tem nenhuma marca de ruim")
        )
        Toast.mostrar(area.janela, texto, "info")
        return False
    texto = area.tr("Marcar um trecho como ruim") if ruim else area.tr("Tirar a marca de trecho ruim")
    area.projeto.pilha.push(MarcarTrechosRuins(area.projeto, novos, texto))
    if ruim:
        Toast.mostrar(
            area.janela,
            area.tr("As contas e as estatísticas pulam o trecho"),
            "sucesso",
            acao=desfazer(area.projeto.pilha),
        )
    return True


def _gravar_e_entrar(area, nome: str, grupos: Pedidos, entrar: Callable, aviso: str, *, sozinho: bool | None = None):
    """Grava as partes e chama ``entrar(projeto, prontas)``, com as prontas de cada captura, dentro de um passo só de
    desfazer (``sozinho``: ele já empilha um comando só, e dispensa o grupo). Devolve a tarefa."""
    projeto = area.projeto
    pedidos: Sequence[PedidoDeRecorte] = [p for _f, dela in grupos for p in dela]
    sozinho = len(grupos) == 1 if sozinho is None else sozinho

    def pronto(tarefa) -> None:
        if tarefa.estado == "falhou":
            Toast.mostrar(area.janela, area.tr("O recorte não foi gravado: {}").format(tarefa.erro), "erro")
        if tarefa.estado != "concluida":
            return
        if area.projeto is not projeto or any(f not in projeto.fontes for f, _p in grupos):
            onde = ", ".join(str(p.destino) for p in pedidos)  # o projeto mudou enquanto gravava
            Toast.mostrar(area.janela, area.tr("O recorte está em {}").format(onde), "info")
            return
        resultado = iter(tarefa.resultado)
        prontas = [[next(resultado) for _p in dela] for _f, dela in grupos]
        if not sozinho:
            projeto.pilha.beginMacro(nome)
        try:
            entrar(projeto, prontas)
        finally:
            if not sozinho:
                projeto.pilha.endMacro()
        Toast.mostrar(area.janela, aviso, "sucesso", acao=desfazer(projeto.pilha))

    return gravar(area, nome, pedidos, pronto)
