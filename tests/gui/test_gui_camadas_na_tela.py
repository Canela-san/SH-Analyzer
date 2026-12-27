"""As camadas da página na tela (``areas/figuras/camadas_na_tela.py``; docs/plan-v1.5.md, FIG-01): a soma no Qt é a do
motor, e um item que anda não refaz a dos outros."""

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PySide6")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dados"))

from PySide6.QtGui import QImage, QPainter  # noqa: E402
from sh_analyzer_gui.areas.figuras.camadas_na_tela import Desenhista, Pilha, pintar  # noqa: E402
from sh_analyzer_gui.dados import arrumar  # noqa: E402
from sh_analyzer_gui.dados.objetos_da_pagina import novo  # noqa: E402
from test_exportar_objetos import VISTAS, banner  # noqa: E402
from test_gui_desenho_da_figura import Dados  # noqa: E402

DADOS = Dados(20_000)


def _numpy(imagem: QImage) -> np.ndarray:
    imagem = imagem.convertToFormat(QImage.Format.Format_RGBA8888)
    return np.frombuffer(imagem.constBits(), np.uint8).reshape(imagem.height(), imagem.width(), 4).astype(int)


def _na_tela(pronta, figura, pilha, vivos=(), emprestadas=None) -> np.ndarray:
    saida = QImage(pronta.largura, pronta.altura, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(saida)
    pintar(p, pronta, figura, arrumar.quadros(figura, pronta.desenhados), pilha, vivos, emprestadas or {})
    p.end()
    return _numpy(saida)


@pytest.fixture
def desenhista(qtbot, tmp_path):
    return Desenhista(banner(tmp_path), VISTAS, DADOS, 100.0)


def test_a_soma_no_qt_e_a_do_motor(desenhista):
    pronta = desenhista.pronta()
    diferenca = np.abs(_na_tela(pronta, pronta.figura, Pilha()) - desenhista.viva.compor().astype(int)).max(axis=2)
    assert diferenca.max() <= 3


def test_mover_mostra_o_lugar_novo_antes_do_desenho(desenhista):
    antes = desenhista.pronta()
    movida = arrumar.mover(antes.figura, {"cartao"}, 2.54, 5.08)  # 10 e 20 px
    pilha = Pilha()
    na_mao = _na_tela(antes, movida, pilha, {"cartao"})
    partes = len(pilha)
    outra = arrumar.mover(antes.figura, {"cartao"}, 5.08, 5.08)
    _na_tela(antes, outra, pilha, {"cartao"})
    assert len(pilha) == partes  # o que está embaixo e em cima não se soma de novo
    assert desenhista.atualizar(movida)
    pronta = desenhista.pronta()
    assert np.abs(na_mao - _na_tela(pronta, movida, Pilha())).max() <= 3
    assert pronta.camadas["qr"] is antes.camadas["qr"] and pronta.camadas["cartao"] is not antes.camadas["cartao"]


def test_a_copia_aparece_com_a_camada_da_original(desenhista):
    pronta = desenhista.pronta()
    copia, ids = arrumar.duplicar(pronta.figura, {"cartao"}, lambda: "novo", 0.0, 20.0)
    vazia = _na_tela(pronta, copia, Pilha(), ids)
    cheia = _na_tela(pronta, copia, Pilha(), ids, {"novo": "cartao"})
    assert np.array_equal(vazia, _na_tela(pronta, pronta.figura, Pilha())) and not np.array_equal(vazia, cheia)


def test_o_escondido_some_e_o_sem_desenho_espera(desenhista):
    pronta = desenhista.pronta()
    f = pronta.figura
    escondida = f.com(objetos=tuple(replace(o, oculto=o.id == "cab") for o in f.objetos))
    assert tuple(_na_tela(pronta, escondida, Pilha())[4, 60, :3]) == (0xF4, 0xF6, 0xFA)
    com_outro = f.com(objetos=(*f.objetos, novo("retangulo", "r", 1.0, 1.0)))
    assert np.array_equal(_na_tela(pronta, com_outro, Pilha()), _na_tela(pronta, f, Pilha()))


def test_a_visao_de_cores_vale_em_cada_camada(desenhista):
    pronta = desenhista.pronta().com_a_visao("cinza")
    pixels = _na_tela(pronta, pronta.figura, Pilha())
    assert np.abs(pixels[..., 0] - pixels[..., 2]).max() <= 2
