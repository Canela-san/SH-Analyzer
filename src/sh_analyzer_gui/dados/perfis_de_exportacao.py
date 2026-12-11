"""Os perfis de exportação e o nome dos arquivos (docs/gui-melhorias.md, 5.3), sem Qt.

* **Os perfis** dizem o que cada destino pede, ligados aos modelos de página (``dados/figura.py``): o IEEE, o PDF com
  as fontes embutidas e 600 dpi nas partes raster; a Elsevier, o PDF e o TIFF de 600 dpi; o relatório FAPESP, o PDF
  para o LaTeX e o PNG de 300 dpi para o editor de texto; o slide, o PNG no dobro do tamanho da tela (1920 px de
  largura no 16:9). Cada perfil sai em um ou mais arquivos (:func:`opcoes_do_perfil`).
* **O modelo do nome** (:func:`nome_pelo_modelo`): ``{figura}_{data}`` e os outros campos de :data:`CAMPOS_DO_NOME`,
  com a extensão do formato no fim; o que não vai num nome de arquivo vira ``_``.
* **Exportar várias** (:func:`plano_da_exportacao`): cada figura em cada saída, numa pasta, com os nomes sem repetir.
"""

from __future__ import annotations

import datetime
import string
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from .exportar_figura import FORMATOS, OpcoesDeExportacao, OpcoesInvalidas
from .figura import Figura


@dataclass(frozen=True)
class PerfilDeExportacao:
    id: str
    nome: str
    saidas: tuple[tuple[str, float], ...]  # (o formato, o dpi)
    descricao: str


PERFIS: dict[str, PerfilDeExportacao] = {
    p.id: p
    for p in (
        PerfilDeExportacao("ieee", "IEEE", (("pdf", 600.0),), "PDF com as fontes embutidas, 600 dpi nas partes raster"),
        PerfilDeExportacao(
            "elsevier",
            "Elsevier",
            (("pdf", 600.0), ("tiff", 600.0)),
            "PDF vetorial e o TIFF de 600 dpi que a submissão também aceita",
        ),
        PerfilDeExportacao(
            "fapesp",
            "Relatório FAPESP",
            (("pdf", 300.0), ("png", 300.0)),
            "PDF para o LaTeX e PNG de 300 dpi para o editor de texto",
        ),
        PerfilDeExportacao(
            "slide", "Slide", (("png", 192.0),), "PNG no dobro do tamanho da tela (1920 px de largura no 16:9)"
        ),
    )
}
PERFIL_DO_MODELO = {
    "ieee_1": "ieee",
    "ieee_2": "ieee",
    "elsevier_1": "elsevier",
    "elsevier_15": "elsevier",
    "elsevier_2": "elsevier",
    "fapesp": "fapesp",
    "slide": "slide",
    "poster": "fapesp",
}
"""O perfil de cada modelo de página (o que a figura feita nele costuma pedir)."""

CAMPOS_DO_NOME = {
    "figura": "o nome da figura",
    "data": "a data (2026-11-28)",
    "hora": "a hora (1432)",
    "formato": "o formato (pdf)",
    "dpi": "o dpi",
    "projeto": "o nome do projeto",
    "n": "o número da figura no projeto",
}
MODELO_PADRAO = "{figura}"


def perfil_do_modelo(id_do_modelo: str) -> PerfilDeExportacao:
    return PERFIS[PERFIL_DO_MODELO.get(id_do_modelo, "fapesp")]


def opcoes_do_perfil(perfil: PerfilDeExportacao, base: OpcoesDeExportacao | None = None) -> list[OpcoesDeExportacao]:
    """As saídas do perfil, com o resto do pedido (o texto editável, as curvas rasterizadas, todos os pontos) de
    ``base``."""
    base = base or OpcoesDeExportacao()
    return [replace(base, formato=formato, dpi=dpi) for formato, dpi in perfil.saidas]


def _limpo(texto: str) -> str:
    return "".join(c if c.isalnum() or c in " -_." else "_" for c in texto).strip()


def conferir_o_modelo(modelo: str) -> None:
    """Levanta ``OpcoesInvalidas`` com o modelo do nome que não vale (um campo desconhecido, a chave sem par)."""
    try:
        campos = [nome for _texto, nome, _formato, _conversao in string.Formatter().parse(modelo) if nome is not None]
    except ValueError:
        raise OpcoesInvalidas(f"o modelo do nome {modelo!r} tem uma chave sem par") from None
    desconhecidos = [c for c in campos if c not in CAMPOS_DO_NOME]
    if desconhecidos or not campos and not modelo.strip():
        raise OpcoesInvalidas(
            f"o modelo do nome {modelo!r} não vale: use {', '.join('{' + c + '}' for c in CAMPOS_DO_NOME)}"
        )


def nome_pelo_modelo(
    modelo: str,
    figura: Figura,
    opcoes: OpcoesDeExportacao,
    *,
    projeto: str = "",
    n: int = 1,
    agora: datetime.datetime | None = None,
) -> str:
    """O nome do arquivo pelo ``modelo`` (``{figura}_{data}``), com a extensão do formato."""
    modelo = modelo.strip() or MODELO_PADRAO
    conferir_o_modelo(modelo)
    agora = agora or datetime.datetime.now()
    valores = {
        "figura": _limpo(figura.nome) or "figura",
        "data": agora.strftime("%Y-%m-%d"),
        "hora": agora.strftime("%H%M"),
        "formato": opcoes.formato,
        "dpi": f"{opcoes.dpi_efetivo:g}",
        "projeto": _limpo(projeto) or "projeto",
        "n": str(n),
    }
    base = _limpo(modelo.format(**valores)) or "figura"
    return base + FORMATOS[opcoes.formato].extensao


def plano_da_exportacao(
    pedidos: Iterable[tuple[Figura, OpcoesDeExportacao]],
    pasta: Path,
    modelo: str,
    *,
    projeto: str = "",
    numeros: dict[str, int] | None = None,
    agora: datetime.datetime | None = None,
) -> list[tuple[Figura, OpcoesDeExportacao, Path]]:
    """Cada ``(figura, opcoes)`` com o arquivo dela na ``pasta``: os nomes que se repetiriam ganham ``-2``, ``-3``…"""
    agora = agora or datetime.datetime.now()
    plano, usados = [], set()
    for figura, opcoes in pedidos:
        nome = nome_pelo_modelo(
            modelo, figura, opcoes, projeto=projeto, agora=agora, n=(numeros or {}).get(figura.id, 1)
        )
        caminho = Path(pasta) / nome
        k = 2
        while caminho.name.lower() in usados:
            caminho = Path(pasta) / f"{Path(nome).stem}-{k}{Path(nome).suffix}"
            k += 1
        usados.add(caminho.name.lower())
        plano.append((figura, opcoes, caminho))
    return plano


__all__ = [
    "CAMPOS_DO_NOME",
    "MODELO_PADRAO",
    "PERFIL_DO_MODELO",
    "PERFIS",
    "PerfilDeExportacao",
    "conferir_o_modelo",
    "nome_pelo_modelo",
    "opcoes_do_perfil",
    "perfil_do_modelo",
    "plano_da_exportacao",
]
