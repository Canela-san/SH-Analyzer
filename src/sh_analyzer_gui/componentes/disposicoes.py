"""As disposições da janela (docs/gui-melhorias.md, seção 2): o jeito da janela guardado com um nome ("Medição",
"Análise", "Apresentação"), num menu (o da disposição das vistas) e na paleta.

Cada uma guarda os painéis da Análise (os abertos e os tamanhos, no ``saveState`` do estúdio), o alfinete de cada
painel (o modo, o lado e o tamanho solto, e se está aberto, também o do Caderno) e a grade das vistas ("uma",
"duas"...). Ficam nas preferências (``janela/disposicoes``), fora do projeto: valem para qualquer projeto. Sem Qt
além do texto guardado; a janela as tira e as aplica (``JanelaPrincipal.disposicao_atual`` e ``aplicar_disposicao``).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

from ..configuracao import gravar, ler_texto

CHAVE = "janela/disposicoes"
LIMITE = 20


@dataclass(frozen=True)
class Disposicao:
    nome: str
    estado: str = ""  # o saveState do estúdio, em base64
    paineis: dict[str, dict] = field(default_factory=dict)  # nome -> {"modo", "lado", "tamanho", "aberto"}
    vistas: str = "uma"

    @classmethod
    def de_dict(cls, d: object) -> Disposicao | None:
        if not isinstance(d, dict) or not isinstance(d.get("nome"), str) or not d["nome"].strip():
            return None
        paineis = d.get("paineis")
        paineis = (
            {k: v for k, v in paineis.items() if isinstance(k, str) and isinstance(v, dict)}
            if isinstance(paineis, dict)
            else {}
        )
        estado, vistas = d.get("estado"), d.get("vistas")
        return cls(
            d["nome"].strip(),
            estado if isinstance(estado, str) else "",
            paineis,
            vistas if isinstance(vistas, str) else "uma",
        )


def ler() -> list[Disposicao]:
    """As guardadas, na ordem em que foram criadas; um valor estragado nas preferências vira a lista vazia."""
    try:
        dados = json.loads(ler_texto(CHAVE) or "[]")
    except ValueError:
        return []
    lista = [Disposicao.de_dict(d) for d in dados] if isinstance(dados, list) else []
    return [d for d in lista if d is not None]


def _gravar(lista: list[Disposicao]) -> None:
    gravar(CHAVE, json.dumps([asdict(d) for d in lista[:LIMITE]], ensure_ascii=False))


def guardar(disposicao: Disposicao) -> list[Disposicao]:
    """Guarda (troca a de mesmo nome, sem diferenciar maiúsculas, no mesmo lugar da lista) e devolve a lista."""
    lista, chave = ler(), disposicao.nome.casefold()
    for i, d in enumerate(lista):
        if d.nome.casefold() == chave:
            lista[i] = disposicao
            break
    else:
        lista.append(disposicao)
    _gravar(lista)
    return lista


def apagar(nome: str) -> list[Disposicao]:
    lista = [d for d in ler() if d.nome.casefold() != nome.casefold()]
    _gravar(lista)
    return lista
