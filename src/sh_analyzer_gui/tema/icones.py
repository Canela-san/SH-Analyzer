"""Os ícones da interface: os do Lucide (``lucide.py``), um traço num quadro de 24 px, recoloridos pelo tema na hora
(docs/gui-plan.md, 12.6).

Cada ícone é um caminho SVG (``svgs.py``, sem Qt); :func:`icone` o desenha com o ``QSvgRenderer`` na cor pedida, no
tamanho e na escala da tela de cada pedido (o :class:`MotorSvg`): nítido em qualquer escala (125 %, 150 %, 300 %), e
não só na 1x e na 2x. Cada desenho fica guardado: pedir o mesmo ícone de novo não redesenha nada.
:func:`icone_com_estados` dá cores diferentes ao ícone ligado e ao desabilitado (os botões de alternar), e
:class:`IconeDoTema` mantém o ícone de um botão ou de uma ação na cor do tema, a cada troca.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from typing import Any

import shiboken6
from PySide6.QtCore import QByteArray, QObject, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QIconEngine, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .aplicar import aparencia
from .svgs import CAMINHOS, svg
from .tokens import Tema

__all__ = ["CAMINHOS", "IconeDoTema", "MotorSvg", "icone", "icone_com_estados", "icone_de_lista", "svg"]

_Modo, _Estado = QIcon.Mode, QIcon.State
_VIVOS: list[QIconEngine] = []
"""Os motores criados no Python: o ``QIcon`` guarda só o ponteiro do C++, e o Python apagaria o motor (e o ícone
cairia) ao soltar a última referência dele."""


@lru_cache(maxsize=1024)
def _renderizador(conteudo: bytes) -> QSvgRenderer:
    return QSvgRenderer(QByteArray(conteudo))


class MotorSvg(QIconEngine):
    """Desenha um ícone do SVG no tamanho e na escala de cada pedido, e guarda o desenho.

    ``desenhos``: (modo, estado) -> o SVG (os bytes, ou uma função do lado lógico pedido que os devolve: a marca tem um
    desenho para os tamanhos pequenos). ``tamanho``: o maior lado, em px lógicos (``None``: qualquer um); como no
    ``QIcon`` de pixmaps, um pedido maior recebe o ícone neste tamanho, e não esticado. ``tamanhos``: os que o
    ``availableSizes`` anuncia (o X11 manda ao sistema os ícones da janela nesses tamanhos). O modo ou o estado que faltam
    seguem o ``QIcon`` de pixmaps: o desabilitado e o selecionado sem desenho próprio saem do normal, pelo estilo."""

    def __init__(
        self,
        desenhos: dict[tuple, bytes | Callable[[int], bytes]],
        tamanho: int | None = None,
        tamanhos: tuple[int, ...] = (),
    ):
        super().__init__()
        self._desenhos, self._tamanho, self._tamanhos = desenhos, tamanho, tamanhos
        self._feitos: dict[tuple, QPixmap] = {}
        if len(_VIVOS) % 128 == 127:  # os de ícones que o Qt já apagou (uma troca de tema) saem da lista
            _VIVOS[:] = [m for m in _VIVOS if shiboken6.isValid(m)]
        _VIVOS.append(self)

    def clone(self) -> QIconEngine:
        return MotorSvg(self._desenhos, self._tamanho, self._tamanhos)

    def key(self) -> str:
        return "sh-analyzer-svg"

    def actualSize(self, size: QSize, mode, state) -> QSize:
        if self._tamanho is None:
            return QSize(size)
        vao = max(0, size.width() - size.height())  # um pedido mais largo que alto: o desenho à esquerda, e o vão
        return QSize(min(size.width() - vao, self._tamanho) + vao, min(size.height(), self._tamanho))

    def availableSizes(self, mode=_Modo.Normal, state=_Estado.Off) -> list[QSize]:
        lados = self._tamanhos or ((self._tamanho,) if self._tamanho is not None else ())
        return [QSize(lado, lado) for lado in lados]

    def pixmap(self, size: QSize, mode, state) -> QPixmap:
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(self, size: QSize, mode, state, scale: float) -> QPixmap:
        lado = self.actualSize(size, mode, state)
        escala = scale if scale > 0 else 1.0
        chave = (lado.width(), lado.height(), mode, state, round(escala, 4))
        feito = self._feitos.get(chave)
        if feito is None:
            feito = self._feitos[chave] = self._desenhar(lado, mode, state, escala)
        return feito

    def paint(self, painter: QPainter, rect: QRect, mode, state) -> None:
        dispositivo = painter.device()
        escala = dispositivo.devicePixelRatioF() if dispositivo is not None else 1.0
        menor = min(rect.width(), rect.height())
        pedido = rect.size() if self._tamanho is None else QSize(menor, menor)  # sem o vão: no meio do retângulo
        mapa = self.scaledPixmap(pedido, mode, state, escala)
        lado = self.actualSize(pedido, mode, state)
        alvo = QRect(0, 0, lado.width(), lado.height())
        alvo.moveCenter(rect.center())
        painter.drawPixmap(alvo, mapa)

    def _achar(self, mode, state) -> tuple[bytes | Callable[[int], bytes], bool]:
        """O desenho do modo e do estado (o do ``QPixmapIconEngine::bestMatch``) e se ele sai do normal pelo estilo."""
        outro_estado = _Estado.On if state == _Estado.Off else _Estado.Off
        if mode in (_Modo.Disabled, _Modo.Selected):
            outro_modo = _Modo.Selected if mode == _Modo.Disabled else _Modo.Disabled
            ordem = [
                (mode, state),
                (_Modo.Normal, state),
                (_Modo.Active, state),
                (mode, outro_estado),
                (_Modo.Normal, outro_estado),
                (_Modo.Active, outro_estado),
                (outro_modo, state),
                (outro_modo, outro_estado),
            ]
        else:
            outro_modo = _Modo.Active if mode == _Modo.Normal else _Modo.Normal
            ordem = [(mode, state), (outro_modo, state), (mode, outro_estado), (outro_modo, outro_estado)]
        for modo, estado in ordem:
            if (modo, estado) in self._desenhos:
                return self._desenhos[(modo, estado)], modo != mode and mode in (_Modo.Disabled, _Modo.Selected)
        return next(iter(self._desenhos.values())), mode in (_Modo.Disabled, _Modo.Selected)

    def _desenhar(self, lado: QSize, mode, state, escala: float) -> QPixmap:
        desenho, gerar = self._achar(mode, state)
        conteudo = desenho(max(lado.width(), lado.height())) if callable(desenho) else desenho
        largura, altura = max(1, round(lado.width() * escala)), max(1, round(lado.height() * escala))
        mapa = QPixmap(largura, altura)
        mapa.fill(Qt.GlobalColor.transparent)
        pintor = QPainter(mapa)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        pintor.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        _renderizador(conteudo).render(pintor, QRectF(0, 0, min(largura, altura) if self._tamanho else largura, altura))
        pintor.end()
        if gerar:
            mapa = _gerado_pelo_estilo(mode, mapa)
        mapa.setDevicePixelRatio(escala)
        return mapa


def _gerado_pelo_estilo(modo, mapa: QPixmap) -> QPixmap:
    """O desabilitado ou o selecionado que o ``QIcon`` de pixmaps geraria (pelo estilo, com a paleta da aplicação)."""
    from PySide6.QtWidgets import QApplication, QStyleOption

    app = QGuiApplication.instance()
    if not isinstance(app, QApplication):
        return mapa
    opcao = QStyleOption()
    opcao.palette = QApplication.palette()
    gerado = QApplication.style().generatedIconPixmap(modo, mapa, opcao)
    return gerado if not gerado.isNull() else mapa


def _icone_svg(desenhos: dict, tamanho: int | None) -> QIcon:
    return QIcon(MotorSvg(desenhos, tamanho))


def _bytes(nome: str, cor: str) -> bytes:
    return svg(nome, cor).encode("utf-8")


@lru_cache(maxsize=512)
def icone(nome: str, cor: str, tamanho: int = 16) -> QIcon:
    """O ícone ``nome`` na cor ``cor``, em até ``tamanho`` px, desenhado na escala de cada tela."""
    return _icone_svg({(_Modo.Normal, _Estado.Off): _bytes(nome, cor)}, tamanho)


@lru_cache(maxsize=256)
def icone_com_estados(
    nome: str, cor: str, cor_ligado: str, cor_desabilitado: str, tamanho: int = 16, nome_ligado: str | None = None
) -> QIcon:
    """O ícone com uma cor para o estado normal, outra para o ligado (``checked``) e outra para o desabilitado. Com
    ``nome_ligado``, o ligado é outro desenho (o cadeado aberto)."""
    ligado = nome_ligado or nome
    desenhos = {}
    for modo, estado, c in (
        (_Modo.Normal, _Estado.Off, cor),
        (_Modo.Normal, _Estado.On, cor_ligado),
        (_Modo.Active, _Estado.Off, cor),
        (_Modo.Active, _Estado.On, cor_ligado),
        (_Modo.Disabled, _Estado.Off, cor_desabilitado),
        (_Modo.Disabled, _Estado.On, cor_desabilitado),
    ):
        desenhos[(modo, estado)] = _bytes(ligado if estado == _Estado.On else nome, c)
    return _icone_svg(desenhos, tamanho)


@lru_cache(maxsize=128)
def icone_de_lista(nome: str, cor: str, cor_selecionado: str, tamanho: int = 16) -> QIcon:
    """O ícone de um item de lista: ``cor`` no item normal e ``cor_selecionado`` no escolhido (a navegação lateral, em
    que o item escolhido fica na cor do acento)."""
    desenhos = {
        (modo, _Estado.Off): _bytes(nome, c)
        for modo, c in ((_Modo.Normal, cor), (_Modo.Active, cor), (_Modo.Selected, cor_selecionado))
    }
    return _icone_svg(desenhos, tamanho)


class IconeDoTema(QObject):
    """Mantém o ícone de ``alvo`` (um botão ou uma ``QAction``: qualquer objeto com ``setIcon``) na cor ``papel``
    do tema (``"texto2"``, ``"acento"``...), redesenhado a cada troca de tema. Filho do alvo: some com ele, e a
    conexão com o tema se desfaz sozinha.

    ``IconeDoTema(botao, "sol")``; para trocar o desenho depois, :meth:`trocar`."""

    def __init__(
        self,
        alvo: QObject,
        nome: str,
        papel: str = "texto2",
        *,
        papel_ligado: str | None = None,
        tamanho: int = 16,
        nome_ligado: str | None = None,
    ):
        super().__init__(alvo)
        self._alvo: Any = alvo  # um botão ou uma ação: tem o setIcon
        self.nome, self.papel, self.papel_ligado, self.tamanho = nome, papel, papel_ligado, tamanho
        self.nome_ligado = nome_ligado
        aparencia().mudou.connect(self._aplicar)
        self._aplicar(aparencia().tema)

    def trocar(self, nome: str, papel: str | None = None) -> None:
        self.nome = nome
        if papel is not None:
            self.papel = papel
        self._aplicar(aparencia().tema)

    def _aplicar(self, tema: Tema) -> None:
        cor = getattr(tema, self.papel)
        ligado = cor if self.papel_ligado is None else getattr(tema, self.papel_ligado)
        self._alvo.setIcon(icone_com_estados(self.nome, cor, ligado, tema.mudo, self.tamanho, self.nome_ligado))
