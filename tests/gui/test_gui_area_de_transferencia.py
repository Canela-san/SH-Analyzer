"""A área de transferência com vários formatos (``componentes/area_de_transferencia.py``): a figura copiada não
derruba o aplicativo na saída (o defeito do PySide6 6.12 com o ``QMimeData`` criado no Python), e a limpeza da saída
só apaga o que o aplicativo pôs."""

import io
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PySide6")

from PIL import Image  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402
from sh_analyzer_gui.componentes import area_de_transferencia as at  # noqa: E402

FONTES = Path(__file__).resolve().parents[2] / "src"


def test_copiar_e_sair_sem_cair():
    codigo = (
        "from PySide6.QtWidgets import QApplication\n"
        "from sh_analyzer_gui.componentes import area_de_transferencia as at\n"
        "app = QApplication([])\n"
        "at.copiar({'image/png': b'png', 'image/svg+xml': b'<svg/>'})\n"
    )
    ambiente = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(FONTES)}
    r = subprocess.run([sys.executable, "-c", codigo], env=ambiente, capture_output=True, timeout=60, check=False)
    assert r.returncode == 0, r.stderr.decode(errors="replace")[-500:]


def test_a_limpeza_so_apaga_o_que_e_nosso(qapp):
    area = QGuiApplication.clipboard()
    at.copiar({"image/svg+xml": b"<svg/>"})
    assert bytes(area.mimeData().data("image/svg+xml").data()) == b"<svg/>"
    area.setText("de outro programa")
    at.limpar_o_que_e_nosso()
    assert area.text() == "de outro programa"
    at.copiar({"image/svg+xml": b"<svg/>"})
    at.limpar_o_que_e_nosso()
    depois = area.mimeData()
    assert depois is None or not depois.hasFormat("image/svg+xml")


def test_a_imagem_do_png_e_a_que_o_qt_abre():
    pixels = np.random.default_rng(2).integers(0, 255, (37, 53, 3), np.uint8)
    saida = io.BytesIO()
    Image.fromarray(pixels, "RGB").save(saida, format="PNG", dpi=(300, 300))
    nossa, do_qt = at.imagem_do_png(saida.getvalue()), QImage.fromData(saida.getvalue(), "PNG")
    assert nossa.convertToFormat(QImage.Format.Format_RGB32) == do_qt.convertToFormat(QImage.Format.Format_RGB32)
    assert nossa.dotsPerMeterX() == do_qt.dotsPerMeterX() == 11811
