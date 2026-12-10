"""O tempo escrito e digitado (componentes/relogio.py)."""

from datetime import datetime

import pytest
from sh_analyzer_gui.componentes.numeros import NumeroInvalido
from sh_analyzer_gui.componentes.relogio import RelogioDaCaptura, escrever_tempo, ler_tempo


@pytest.mark.parametrize(
    ("segundos", "texto"),
    [(0.25, "250 ms"), (0.0, "0 s"), (12.5, "12,5 s"), (1800.3, "1 800,3 s"), (3599.999997, "3 599,999997 s")],
)
def test_o_tempo_escrito_e_lido_de_volta(segundos, texto):
    escrito = escrever_tempo(segundos)
    assert escrito.replace(" ", " ").replace(" ", " ") == texto.replace(" ", " ")
    assert ler_tempo(escrito) == pytest.approx(segundos, abs=1e-9)


@pytest.mark.parametrize(
    ("texto", "segundos"), [("30 min", 1800), ("1,5 h", 5400), ("300 ms", 0.3), ("00:30:00", 1800), ("2:05,5", 125.5)]
)
def test_as_outras_formas_de_dizer_o_tempo(texto, segundos):
    assert ler_tempo(texto) == pytest.approx(segundos)


def test_a_hora_do_dia_dentro_da_captura():
    relogio = RelogioDaCaptura(datetime(2026, 12, 10, 23, 50), 3600.0)
    assert relogio.hora(1200.5, 1) == "00:10:00,5"
    assert ler_tempo("00:10:00,5", relogio) == pytest.approx(1200.5)  # passou da meia-noite
    assert ler_tempo("12:00:00", relogio) == 43_200  # fora da captura: o tempo passado


@pytest.mark.parametrize("texto", ["", "abc", "1:2:3:4", "5 V"])
def test_o_que_nao_e_tempo(texto):
    with pytest.raises(NumeroInvalido):
        ler_tempo(texto)
