"""Arrastar uma vista (docs/gui-melhorias.md, 5.2): da árvore do projeto ou da lista das vistas da área Figuras até
a página de uma figura. O que vai junto é só o id da vista (:data:`MIME_DA_VISTA`)."""

from __future__ import annotations

from PySide6.QtCore import QMimeData

MIME_DA_VISTA = "application/x-sh-analyzer-vista"


def dados_da_vista(id_da_vista: str) -> QMimeData:
    dados = QMimeData()
    dados.setData(MIME_DA_VISTA, id_da_vista.encode("utf-8"))
    return dados


def vista_dos_dados(dados) -> str | None:
    """O id da vista arrastada (``None``: não é uma vista)."""
    if dados is None or not dados.hasFormat(MIME_DA_VISTA):
        return None
    return bytes(dados.data(MIME_DA_VISTA)).decode("utf-8", "replace") or None


__all__ = ["MIME_DA_VISTA", "dados_da_vista", "vista_dos_dados"]
