"""O que cada vista escreve na tela contra a verdade (GAR-01 do docs/plan-v1.5.md): a tensão e a corrente de uma carga de
resposta conhecida, com a frequência quebrada da tomada (60,0055 Hz). As contas já passam pelo
``tests/dados/test_contra_a_verdade.py``; aqui, a unidade, o prefixo e a linha certa da tabela."""

import math

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from capturas_sinteticas import FS_TOTAL_2CH, escrever_bin  # noqa: E402
from dialogos_falsos import DialogosFalsos  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.areas.analise.vistas_de_analise import texto_da_tabela  # noqa: E402
from sh_analyzer_gui.componentes.numeros import ler_numero  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402

FS = FS_TOTAL_2CH / 2
F = 60.0055
ESPERA_MS = 20_000
RMS_V, RMS_I = math.sqrt((8**2 + 0.16**2 + 0.24**2 + 0.02**2) / 2), math.sqrt((3**2 + 0.6**2 + 0.03**2) / 2)
P = (8 * 3 * math.cos(math.radians(30)) + 0.16 * 0.6 * math.cos(0.5) + 0.02 * 0.03 * math.cos(1.0)) / 2
THD = math.hypot(0.16, 0.24) / 8

NA_TELA = {
    "xy": ("tabela_potencia", 1, {
        "f₁": (F, "Hz", 1e-4), "V": (RMS_V, "V", 1e-4), "I": (RMS_I, "A", 3e-4), "P": (P, "W", 1e-3),
        "S": (RMS_V * RMS_I, "VA", 1e-3), "FP": (P / (RMS_V * RMS_I), "", 1e-4), "Q₁": (6.0, "var", 1e-3),
        "cos φ₁": (math.cos(math.radians(30)), "", 1e-4), "φ₁": (30.0, "°", 0.01),
        "THD V": (100 * math.sqrt(2 * RMS_V**2 - 64) / 8, "%", 0.002),
    }),
    "harmonicos": ("tabela_harmonicos", 2, {
        "1": (8 / math.sqrt(2), "V", 1e-3), "3": (0.16 / math.sqrt(2), "V", 1e-4), "5": (0.24 / math.sqrt(2), "V", 1e-4),
    }),
    "histograma": ("tabela_estatisticas", 1, {"RMS": (RMS_V, "V", 1e-3), "Fator de crista": (1.3825, "", 2e-3)}),
    "qualidade": ("tabela_qualidade", 2, {
        "Frequência": (F, "Hz", 1e-3), "RMS": (RMS_V, "V", 1e-3), "THD": (100 * THD, "%", 0.002),
        "RMS de 9 a 150 kHz": (0.02 / math.sqrt(2), "V", 1e-4),
    }),
    "metricas": ("tabela_metricas", 1, {
        "Tom": (F, "Hz", 2e-3), "Amplitude": (8.0, "V", 1e-3), "RMS CA": (RMS_V, "V", 1e-3),
        "THD": (20 * math.log10(THD), "dB", 0.02), "Saltos acima do limite": (0.0, "", 0.0),
    }),
    "instrumento": ("tabela_instrumento", 2, {
        "Disparo": (F, "Hz", 1e-3), "canal 0 · rede": (RMS_V, "V", 1e-3),
    }),
    "bandas": ("tabela_bandas", 2, {"15,9 kHz": (0.02 / math.sqrt(2), "V", 1e-4)}),
}  # fmt: skip
"""``{vista: (a tabela, a coluna, {linha: (o valor certo, a unidade, a tolerância)})}``."""


@pytest.fixture
def janela(qapp, config_limpa, qtbot):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1600, 900)
    j.show()
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def test_o_que_cada_vista_escreve(janela, tmp_path, qtbot):
    from PySide6.QtWidgets import QTableWidget

    n = round(300 * FS / F)
    w, h = 2 * np.pi * F * np.arange(n) / FS, 2 * np.pi * 16_000 * np.arange(n) / FS
    rng = np.random.default_rng(1)
    v = 8 * np.sin(w) + 0.16 * np.sin(3 * w + 0.4) + 0.24 * np.sin(5 * w + 2.1) + 0.02 * np.sin(h)
    i = 3 * np.sin(w - math.radians(30)) + 0.6 * np.sin(3 * w + 0.9) + 0.03 * np.sin(h + 1.0)
    sinais = [v + rng.normal(0, 1e-3, n), i / 2 + rng.normal(0, 1e-3, n)]  # a sonda da corrente dá 2 A por volt
    arquivo = escrever_bin(tmp_path / "rede.bin", sinais, versao=9, extensao={"ganhos": [1.0, 2.0]})
    (fonte,) = janela.controle.abrir_capturas([arquivo])
    janela.area.plotar_canal(fonte, 0)
    janela.area.plotar_canal(fonte, 1)
    errados = []
    for tipo, (nome, coluna, certos) in NA_TELA.items():
        janela.acoes[tipo].trigger()
        widget = janela.area.widget_da_vista(janela.vista_ativa())
        widget._mudar(trecho="captura")
        qtbot.waitUntil(lambda w=widget: w.resultado is not None and w.opcoes_calculadas == w.opcoes, timeout=ESPERA_MS)
        tabela = next(t for t in widget.findChildren(QTableWidget) if t.objectName() == nome)
        linhas = {linha.split("\t")[0]: linha.split("\t") for linha in texto_da_tabela(tabela).splitlines()}
        for rotulo, (certo, unidade, tolerancia) in certos.items():
            texto = linhas[rotulo][coluna].split(" ± ")[0].replace("−", "-")
            if unidade and not texto.endswith(unidade):  # "14,14 ± 0,46 mV": a unidade vem depois da incerteza
                texto += " " + linhas[rotulo][coluna].split()[-1]
            if not abs(ler_numero(texto, unidade) - certo) <= tolerancia:
                errados.append(f"{tipo}, {rotulo}: {linhas[rotulo][coluna]!r}, e o certo é {certo:.6g} {unidade}")
    assert not errados, "\n".join(errados)
