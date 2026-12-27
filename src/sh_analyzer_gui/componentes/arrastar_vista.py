"""Arrastar até a página de uma figura: uma vista (docs/gui-melhorias.md, 5.2), da árvore do projeto ou do painel de inserir
da área Figuras, e uma forma pronta (docs/plan-v1.5.md, FIG-06). O que vai junto é só o id."""

from __future__ import annotations

from PySide6.QtCore import QMimeData

MIME_DA_VISTA = "application/x-sh-analyzer-vista"
MIME_DO_OBJETO = "application/x-sh-analyzer-forma"
IMAGENS = (".png", ".jpg", ".jpeg", ".tif", ".tiff")


def dados_da_vista(id_da_vista: str) -> QMimeData:
    dados = QMimeData()
    dados.setData(MIME_DA_VISTA, id_da_vista.encode("utf-8"))
    return dados


def vista_dos_dados(dados) -> str | None:
    """O id da vista arrastada (``None``: não é uma vista)."""
    if dados is None or not dados.hasFormat(MIME_DA_VISTA):
        return None
    return bytes(dados.data(MIME_DA_VISTA)).decode("utf-8", "replace") or None


def dados_do_objeto(id_da_forma: str) -> QMimeData:
    dados = QMimeData()
    dados.setData(MIME_DO_OBJETO, id_da_forma.encode("utf-8"))
    return dados


def objeto_dos_dados(dados) -> str | None:
    """O id da forma pronta arrastada (``None``: não é uma)."""
    if dados is None or not dados.hasFormat(MIME_DO_OBJETO):
        return None
    return bytes(dados.data(MIME_DO_OBJETO)).decode("utf-8", "replace") or None


def imagens_dos_dados(dados) -> list[str]:
    """Os arquivos de imagem arrastados de fora (o gerenciador de arquivos) ou do painel de inserir."""
    if dados is None or not dados.hasUrls():
        return []
    return [c for u in dados.urls() if (c := u.toLocalFile()).lower().endswith(IMAGENS)]


__all__ = [
    "IMAGENS",
    "imagens_dos_dados",
    "MIME_DA_VISTA",
    "MIME_DO_OBJETO",
    "dados_da_vista",
    "dados_do_objeto",
    "objeto_dos_dados",
    "vista_dos_dados",
]
