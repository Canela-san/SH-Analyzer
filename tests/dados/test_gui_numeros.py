"""Ler e escrever números com prefixo do SI (``sh_analyzer_gui.componentes.numeros``). Sem Qt."""

import math
import re
from pathlib import Path

import pytest
import sh_analyzer_gui
from sh_analyzer_gui.componentes.numeros import (
    NumeroInvalido,
    decimal,
    decimal_no_texto,
    formatar_campo,
    formatar_com_incerteza,
    formatar_si,
    ler_numero,
    quantos,
)


@pytest.mark.parametrize(
    "texto, unidade, valor",
    [
        ("2500", "", 2500.0),
        ("2,5k", "", 2500.0),
        ("2.5k", "", 2500.0),
        ("2,5 k", "", 2500.0),
        ("1,2 mV", "V", 1.2e-3),
        ("1,2mV", "V", 1.2e-3),
        ("3e-6", "", 3e-6),
        ("-3,3 m", "", -3.3e-3),
        ("4,7µ", "", 4.7e-6),
        ("4,7u", "", 4.7e-6),
        ("10 MHz", "Hz", 1e7),
        ("100 n", "", 1e-7),
        ("2 p", "", 2e-12),
        ("1.234,5", "", 1234.5),
        ("1,234.5", "", 1234.5),
        ("1.500", "", 1.5),
        ("+7", "", 7.0),
        ("0,5 V", "V", 0.5),
        ("5 m", "m", 5.0),
        ("5 mm", "m", 5e-3),
        ("1 000", "", 1000.0),
        (" 12 ", "", 12.0),
        ("23,5 °C", "°C", 23.5),
        ("-40°F", "°F", -40.0),
        ("50 %", "%", 50.0),
        ("2 kg", "kg", 2.0),
        ("760 mmHg", "mmHg", 760.0),
        ("9,8 m/s²", "m/s²", 9.8),
        ("3 mg", "g", 3e-3),
        ("1,5 kPa", "Pa", 1500.0),
    ],
)
def test_ler_numero(texto, unidade, valor):
    assert ler_numero(texto, unidade) == pytest.approx(valor)


@pytest.mark.parametrize(
    "texto, unidade",
    [
        ("", ""),
        ("abc", ""),
        ("1,2,3", ""),
        ("1.2.3", ""),
        ("2 kHz", "V"),
        ("2 x", ""),
        ("inf", ""),
        ("1e999", ""),
        ("2 m°C", "°C"),
        ("3 k%", "%"),
        ("1 Mkg", "kg"),
    ],
)
def test_ler_numero_invalido(texto, unidade):
    with pytest.raises(NumeroInvalido):
        ler_numero(texto, unidade)


@pytest.mark.parametrize(
    "valor, unidade, texto",
    [
        (2500, "Hz", "2,5 kHz"),
        (127.34, "V", "127,3 V"),
        (0.0012, "V", "1,2 mV"),
        (59.998, "Hz", "60 Hz"),
        (0, "A", "0 A"),
        (-4.7e-6, "F", "−4,7 µF"),
        (1e7, "Hz", "10 MHz"),
        (999.96, "V", "1 kV"),
        (1500, "", "1,5 k"),
        (3.0, "", "3"),
        (123456, "S/s", "123,5 kS/s"),
        (23.456, "°C", "23,46 °C"),
        (-40, "°F", "−40 °F"),
        (0.0123, "%", "0,0123 %"),
        (101325, "Pa", "101,3 kPa"),
        (2.5e-3, "g", "2,5 mg"),
        (1.5e12, "psi", "1,5e12 psi"),
        (3e-6, "°C", "3e-6 °C"),
        (1234.6, "rpm", "1235 rpm"),
        (75.0, "kg", "75 kg"),
    ],
)
def test_formatar_si(valor, unidade, texto):
    assert formatar_si(valor, unidade) == texto


def test_formatar_em_ingles_e_o_que_nao_e_numero():
    assert formatar_si(2500, "Hz", decimal=".") == "2.5 kHz"
    assert formatar_si(59.998, "Hz", digitos=5) == "59,998 Hz"
    assert formatar_si(math.nan, "V") == "—" and formatar_si(math.inf) == "—"


@pytest.mark.parametrize("valor", [1e-11, 3.3e-7, 0.05, 1.0, 42.0, 2.2e3, 7.5e5, 4e8, -2.5e12])
@pytest.mark.parametrize("unidade", ["V", "°C"])
def test_ida_e_volta(valor, unidade):
    assert ler_numero(formatar_si(valor, unidade, digitos=6), unidade) == pytest.approx(valor, rel=1e-5)


@pytest.mark.parametrize(
    "segundos, texto",
    [
        (0, "0 s"),
        (0.0042, "0,0042 s"),
        (4.2, "4,2 s"),
        (59.4, "59 s"),
        (60, "1 min"),
        (750, "12 min 30 s"),
        (3600, "1 h 00"),
        (3720, "1 h 02"),
        (96_000, "26 h 40"),
        (math.nan, "—"),
        (-1, "—"),
    ],
)
def test_formatar_duracao(segundos, texto):
    from sh_analyzer_gui.componentes.numeros import formatar_duracao

    assert formatar_duracao(segundos) == texto


@pytest.mark.parametrize(
    ("valor", "especificacao", "virgula", "ponto"),
    [
        (2097152, "d", "2 097 152", "2 097 152"),  # o espaço fino nos milhares, nos dois
        (8192, "d", "8192", "8192"),  # menos de 5 algarismos: junto
        (5.2431, ".3f", "5,243", "5.243"),
        (399998.72, ".2f", "399\u202f998,72", "399\u202f998.72"),  # as casas fixas também agrupam
        (-12345.5, ".1f", "−12\u202f345,5", "−12\u202f345.5"),
        (9999.5, ".1f", "9999,5", "9999.5"),
        (19.357, "g", "19,357", "19.357"),
    ],
)
def test_formatar_campo(valor, especificacao, virgula, ponto):
    from sh_analyzer_gui.componentes import numeros

    antes = numeros.separador_decimal()
    try:
        numeros.definir_separador_decimal(",")
        assert numeros.formatar_campo(valor, especificacao) == virgula
        numeros.definir_separador_decimal(".")
        assert numeros.formatar_campo(valor, especificacao) == ponto
    finally:
        numeros.definir_separador_decimal(antes)


def test_formatar_data_hora_na_hora_local_com_o_fuso():
    import datetime

    from sh_analyzer_gui.componentes.numeros import formatar_data_hora

    brasilia = datetime.timezone(datetime.timedelta(hours=-3))
    assert formatar_data_hora("2026-11-28T21:10:25+00:00", brasilia) == "28/11/2026 18:10:25 (UTC−03:00)"
    india = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    assert formatar_data_hora("2026-11-28T21:10:25", india) == "29/11/2026 02:40:25 (UTC+05:30)"  # sem fuso: UTC
    assert formatar_data_hora("data inválida (cabeçalho corrompido)") == "data inválida (cabeçalho corrompido)"


# ------------------------------------------------------------------ a escrita igual em toda tela (DEF-12)


def test_o_sinal_de_menos_e_nunca_um_zero_negativo():
    """ "-172,83 nV" com um hífen e "-0 ± 17 mA" (v1.4.7): cada tela escrevia o sinal do seu jeito."""
    assert formatar_si(-172.83e-9, "V", 5) == "−172,83 nV"
    assert formatar_com_incerteza(-0.0003, 0.017, "A") == "0 ± 17 mA"
    assert formatar_com_incerteza(-0.0213, 0.017, "A") == "−21 ± 17 mA"
    assert formatar_campo(-0.0004, ".2f") == "0,00" and formatar_campo(-1.5, ".2f") == "−1,50"
    assert formatar_campo(-12_345, "d") == "−12\u202f345"
    assert decimal("-2.50 dB") == "−2,50 dB" and decimal("1.5e-08") == "1,5e-08"
    assert decimal("-0.00 dB") == "0,00 dB" and decimal("-0.05") == "−0,05"
    assert ler_numero("−21,5 mV", "V") == pytest.approx(-0.0215)  # o que se escreve se lê de volta


def test_os_numeros_dentro_de_um_texto():
    assert decimal_no_texto("canal 0: de -0.3825 a +0.3822 V no pino") == "canal 0: de −0,3825 a +0,3822 V no pino"
    assert decimal_no_texto("kernel 5.10.168-ti-r71, 192.168.7.2") == "kernel 5.10.168-ti-r71, 192.168.7.2"


def test_os_algarismos_de_uma_coluna_ficam_todos():
    """Numa tabela, "2,1 A" ao lado de "2,1001 A" parecia uma medida pior."""
    assert formatar_si(2.1, "A", 5) == "2,1 A"
    assert formatar_si(2.1, "A", 5, completo=True) == "2,1000 A"
    assert formatar_si(0.0, "A", 5, completo=True) == "0 A"
    assert formatar_si(23.4, "°C", 4, completo=True) == "23,40 °C"


def test_o_singular_e_o_milhar():
    assert quantos(1, "{} agregado", "{} agregados") == "1 agregado"
    assert quantos(0, "{} agregado", "{} agregados") == "0 agregados"
    assert quantos(1_048_536, "{} amostra", "{} amostras") == "1\u202f048\u202f536 amostras"


def test_nenhuma_tela_escreve_um_numero_por_conta_propria():
    """O sinal, o separador decimal e os milhares saem de ``componentes/numeros.py``: escrito à mão, um texto ficava com a
    vírgula num aplicativo em inglês, ou com o hífen."""
    raiz = Path(sh_analyzer_gui.__file__).parent
    padrao = re.compile(r'replace\("[-.]", ?"[−,]"\)|:,(\.\d+f)?\}.*replace\(","')
    achados = [
        f"{arquivo.relative_to(raiz)}:{n}"
        for pasta in ("areas", "componentes", "graficos", "partes_da_janela")
        for arquivo in (raiz / pasta).rglob("*.py")
        if arquivo.name != "numeros.py"
        for n, linha in enumerate(arquivo.read_text(encoding="utf-8").splitlines(), start=1)
        if padrao.search(linha)
    ]
    assert achados == []
