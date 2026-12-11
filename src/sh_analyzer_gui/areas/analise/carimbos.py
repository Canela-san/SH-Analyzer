"""Os carimbos das anotações (docs/gui-melhorias.md, seção 4): um estilo de anotação salvo com nome ("Destaque
vermelho", "Nota discreta"), como os modelos de estilo das figuras. A barra de anotação e o menu da anotação os
aplicam às escolhidas e às próximas (:meth:`AnotacoesDaVista.aplicar_estilo
<sh_analyzer_gui.areas.analise.anotacoes.AnotacoesDaVista.aplicar_estilo>`).

Eles são do usuário, e não do projeto: ficam nas preferências (``anotacoes/carimbos``, um JSON com a lista de
``{"nome", "estilo"}``), e valem em todas as vistas e em todos os projetos. Um carimbo que não vale (o arquivo
mexido à mão) fica de fora, calado.
"""

from __future__ import annotations

import json

from ...configuracao import gravar, ler_texto
from ...dados.anotacoes import Anotacao, AnotacaoInvalida

CHAVE = "anotacoes/carimbos"
CAMPOS = (
    "cor",
    "espessura",
    "traco",
    "opacidade",
    "preenchimento",
    "opacidade_do_fundo",
    "fonte",
    "negrito",
    "italico",
    "caixa",
    "ponta",
    "forma",
)
"""O que um carimbo guarda: o estilo (sem a posição, o texto nem o tipo)."""
MAXIMO = 40


def _valido(estilo) -> dict | None:
    if not isinstance(estilo, dict):
        return None
    estilo = {k: v for k, v in estilo.items() if k in CAMPOS}
    try:
        Anotacao("carimbo", "texto", 0.0, **estilo)
    except (AnotacaoInvalida, TypeError):
        return None
    return estilo


def carimbos() -> list[tuple[str, dict]]:
    """Os carimbos salvos, na ordem em que foram salvos: ``(nome, estilo)``."""
    try:
        dados = json.loads(ler_texto(CHAVE, "") or "[]")
    except ValueError:
        return []
    saida, nomes = [], set()
    for item in dados if isinstance(dados, list) else []:
        if not isinstance(item, dict):
            continue
        nome, estilo = item.get("nome"), _valido(item.get("estilo"))
        if isinstance(nome, str) and nome.strip() and estilo is not None and nome.strip() not in nomes:
            nomes.add(nome.strip())
            saida.append((nome.strip(), estilo))
    return saida


def _gravar(lista: list[tuple[str, dict]]) -> None:
    gravar(CHAVE, json.dumps([{"nome": n, "estilo": e} for n, e in lista[-MAXIMO:]], ensure_ascii=False))


def salvar(nome: str, estilo: dict) -> None:
    """Guarda o ``estilo`` com o ``nome`` (o de mesmo nome é trocado, no mesmo lugar). Levanta ``ValueError`` com
    o nome vazio ou o estilo que não vale."""
    nome = nome.strip()
    if not nome:
        raise ValueError("o carimbo precisa de um nome")
    valido = _valido({k: v for k, v in estilo.items() if k in CAMPOS})
    if valido is None:
        raise ValueError("o estilo do carimbo não vale")
    lista = carimbos()
    for i, (outro, _e) in enumerate(lista):
        if outro == nome:
            lista[i] = (nome, valido)
            break
    else:
        lista.append((nome, valido))
    _gravar(lista)


def apagar(nome: str) -> None:
    _gravar([(n, e) for n, e in carimbos() if n != nome])


__all__ = ["CAMPOS", "CHAVE", "apagar", "carimbos", "salvar"]
