"""O OpenGL opcional nos gráficos (docs/gui-melhorias.md, 3 e 7): os gráficos do PyQtGraph desenham por um
``QOpenGLWidget`` (a placa de vídeo pinta as curvas pelo QPainter), para muitos traços ao vivo. Desligado é o padrão:
um driver de vídeo antigo pisca ou pinta de preto, e no software (sem placa) fica mais lento.

:func:`definir_opengl` vale na hora: os gráficos abertos trocam o viewport, e os novos nascem com ele (a opção
``useOpenGL`` do PyQtGraph)."""

from __future__ import annotations

import pyqtgraph as pg
from PySide6.QtWidgets import QApplication

_ligado = False


def opengl_disponivel() -> bool:
    """Se o Qt tem o ``QOpenGLWidget`` e cria um contexto OpenGL nesta tela (o ``offscreen`` dos testes não cria)."""
    try:
        from PySide6.QtGui import QOpenGLContext
        from PySide6.QtOpenGLWidgets import QOpenGLWidget  # noqa: F401
    except ImportError:
        return False
    contexto = QOpenGLContext()
    return bool(contexto.create())


def opengl_ligado() -> bool:
    return _ligado


def definir_opengl(ligado: bool) -> int:
    """Liga ou desliga o OpenGL nos gráficos; devolve quantos gráficos abertos trocaram de viewport."""
    global _ligado
    _ligado = bool(ligado)
    pg.setConfigOptions(useOpenGL=_ligado)
    trocados = 0
    if QApplication.instance() is None:
        return trocados
    for widget in QApplication.allWidgets():
        if isinstance(widget, pg.GraphicsView):
            antes = widget.viewport()
            widget.useOpenGL(_ligado)                  # o PyQtGraph só troca o viewport que não é o pedido
            trocados += widget.viewport() is not antes
    return trocados


__all__ = ["definir_opengl", "opengl_disponivel", "opengl_ligado"]
