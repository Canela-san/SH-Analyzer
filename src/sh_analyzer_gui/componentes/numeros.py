"""Ler e escrever números com prefixo do SI, no padrão brasileiro (docs/gui-plan.md, 12.4): o que o campo
numérico aceita ("2,5k", "2500", "1,2 mV", "3e-6") e como as medidas aparecem ("2,5 kHz", "127,3 V").

**A leitura** aceita a vírgula ou o ponto como separador decimal. Com os dois no mesmo número, o último é o decimal e
o outro, o dos milhares ("1.234,5" ou "1,234.5"); com um só, ele é o decimal ("1.500" = 1,5: num campo de medida,
um número com ponto é quase sempre decimal). Espaços são ignorados. O prefixo (``p n µ u m k M G``) e a unidade são
opcionais; a unidade, se vier, tem de ser a do campo. "m" é mili e "M", mega. Uma unidade sem prefixo (°C, %, psi:
``unidades.aceita_prefixos``) não leva um, nem na leitura nem na escrita ("23,46 °C").

**A escrita** escolhe o prefixo que deixa a mantissa entre 1 e 1000 (o formato de engenharia), com ``digitos``
algarismos significativos, sem zeros à direita (com eles, ``completo``, nas colunas de uma tabela), e o separador decimal
das configurações (:func:`separador_decimal`: a vírgula, por padrão, ou o ponto). O menos é o sinal tipográfico, e um valor
que arredonda para zero sai sem ele. :func:`decimal` faz as três coisas num número já escrito pelo Python, e
:func:`quantos` escreve uma contagem ("1 agregado", "1 048 536 amostras"). Uma tela nunca escreve um número por conta
própria (DEF-12 do docs/plan-v1.5.md).

Sem Qt: roda e se testa sem interface.
"""

from __future__ import annotations

import datetime
import math
import re
from functools import partial

from ..dados.unidades import PREFIXO_DO_EXPOENTE, PREFIXOS_DO_SI, aceita_prefixos, expoente_de_engenharia

SEPARADORES = (",", ".")
_separador = ","

_NUMERO = re.compile(r"^([+-]?[0-9.,]*[0-9][0-9.,]*(?:[eE][+-]?[0-9]+)?)([pnµumkMG]?)(.*)$")


def separador_decimal() -> str:
    """O separador decimal da escrita (``","`` ou ``"."``), o das configurações."""
    return _separador


def definir_separador_decimal(separador: str) -> None:
    """Troca o separador decimal de tudo o que se escreve daqui em diante (a leitura aceita os dois sempre)."""
    global _separador
    if separador not in SEPARADORES:
        raise ValueError(f"separador decimal desconhecido: {separador!r} (use {' ou '.join(SEPARADORES)})")
    _separador = separador


MENOS = "−"
_ZERO_NEGATIVO = re.compile(r"(?<![\w.,)])-(?=0(?:\.0*)?(?![\d.]))")
_HIFEN_DE_MENOS = re.compile(r"(?<![\w.,)])-(?=\.?\d)")


def _com_o_sinal(texto: str) -> str:
    """O menos tipográfico no lugar do hífen, e nenhum num zero ("-0.00"): antes de o separador decimal ser trocado."""
    return _HIFEN_DE_MENOS.sub(MENOS, _ZERO_NEGATIVO.sub("", texto)) if "-" in texto else texto


def decimal(texto: str) -> str:
    """Um número já escrito pelo Python (``f"{x:.2f}"``, ``repr``) no jeito da tela: o sinal e o separador decimal das
    configurações."""
    texto = _com_o_sinal(texto)
    return texto if _separador == "." else texto.replace(".", _separador)


_NUMERO_NO_TEXTO = re.compile(r"(?<![\w.])-?\d+\.\d+(?![\d.]*\.?\d)")


def decimal_no_texto(texto: str) -> str:
    """Um texto do motor ou do cabeçalho de uma captura ("de -0.3825 a +0.3822 V") com os números no jeito da tela. Uma versão
    ou um endereço ("5.10.168") ficam como estão."""
    return _NUMERO_NO_TEXTO.sub(lambda m: decimal(m.group(0)), texto)


ESPACO_DO_MILHAR = "\u202f"
"""O separador de milhar: o espaço fino inquebrável (o do SI e da ABNT), que não se confunde com a vírgula nem com o
ponto decimal."""


def formatar_campo(valor: float, especificacao: str) -> str:
    """Um número com a especificação do ``format`` (``".3f"``, ``"g"``, ``"d"``) no jeito da tela: o separador
    decimal das configurações e, nos números de 5 algarismos ou mais (os inteiros e os de casas fixas), o espaço fino
    entre os milhares ("2 097 152", "399 998,72").
    É o ``numero`` que a interface passa ao ``api.descrever_cabecalho``."""
    if especificacao == "d":
        inteiro = int(valor)
        return _com_o_sinal(f"{inteiro:,d}" if abs(inteiro) >= 10_000 else str(inteiro)).replace(",", ESPACO_DO_MILHAR)
    if especificacao.endswith("f") and abs(valor) >= 10_000:
        # As casas fixas também agrupam ("399 998,72 Hz", ao lado do "400 000 Hz" de um inteiro).
        agrupado = format(valor, "," + especificacao).replace(",", "\0")
        return decimal(agrupado).replace("\0", ESPACO_DO_MILHAR)
    return decimal(format(valor, especificacao))


def quantos(n: int, um: str, varios: str) -> str:
    """Uma contagem: "1 agregado", "3 agregados", "1 048 536 amostras". ``um`` e ``varios``: os dois textos, já traduzidos, com
    um ``{}`` no lugar do número."""
    return (um if n == 1 else varios).format(formatar_campo(n, "d"))


class NumeroInvalido(ValueError):
    """O texto não é um número que o campo aceita (com a mensagem pronta para mostrar)."""


def _mantissa(texto: str) -> float:
    expoente = ""
    m = re.search(r"[eE][+-]?[0-9]+$", texto)
    if m:
        texto, expoente = texto[: m.start()], m.group(0)
    virgulas, pontos = texto.count(","), texto.count(".")
    if virgulas and pontos:
        decimal = "," if texto.rfind(",") > texto.rfind(".") else "."
        milhar = "." if decimal == "," else ","
        texto = texto.replace(milhar, "").replace(decimal, ".")
    elif virgulas > 1 or pontos > 1:
        raise NumeroInvalido("mais de um separador decimal")
    else:
        texto = texto.replace(",", ".")
    return float(texto + expoente)


def ler_numero(texto: str, unidade: str = "") -> float:
    """O valor de ``texto`` (ver o docstring do módulo). Levanta :class:`NumeroInvalido`."""
    limpo = "".join(texto.split()).replace(MENOS, "-")  # o split leva também os espaços finos e os inquebráveis
    if not limpo:
        raise NumeroInvalido("vazio")
    m = _NUMERO.match(limpo)
    if not m:
        raise NumeroInvalido(f"'{texto}' não é um número")
    numero, prefixo, resto = m.groups()
    if unidade and prefixo + resto == unidade:  # "5 m" num campo em metros: a unidade, não mili
        prefixo, resto = "", unidade
    if resto and resto != unidade:
        raise NumeroInvalido(f"unidade '{resto}' não é a do campo ({unidade or 'sem unidade'})")
    if prefixo and unidade and not aceita_prefixos(unidade):
        raise NumeroInvalido(f"{unidade} não leva prefixo do SI")
    try:
        valor = _mantissa(numero) * 10.0 ** PREFIXOS_DO_SI[prefixo]
    except ValueError as e:
        raise NumeroInvalido(f"'{texto}' não é um número ({e})") from None
    if not math.isfinite(valor):
        raise NumeroInvalido("o número tem de ser finito")
    return valor


def formatar_si(
    valor: float, unidade: str = "", digitos: int = 4, decimal: str | None = None, *, completo: bool = False
) -> str:
    """``valor`` com prefixo do SI e ``digitos`` algarismos significativos: ``formatar_si(2500, "Hz") == "2,5 kHz"``.
    Numa unidade que não aceita prefixo (°C, %, psi: ``unidades.aceita_prefixos``), os algarismos na unidade:
    ``formatar_si(23.456, "°C") == "23,46 °C"``. ``decimal`` (``","`` ou ``"."``) troca o separador das configurações
    só nesta chamada. ``completo``: com os zeros à direita ("2,1000 A"), para os números de uma coluna mostrarem a mesma
    resolução."""
    decimal = decimal or _separador
    if not math.isfinite(valor):
        return "—"
    if valor == 0:
        return f"0 {unidade}".strip()
    if unidade and not aceita_prefixos(unidade):
        return f"{_sem_prefixo(valor, digitos, decimal, completo)} {unidade}"
    expoente = expoente_de_engenharia(valor)
    mantissa = valor / 10.0**expoente
    casas = max(0, digitos - 1 - int(math.floor(math.log10(abs(mantissa)))))
    texto = f"{mantissa:.{casas}f}"
    if abs(float(texto)) >= 1000 and expoente < 9:  # o arredondamento passou de 999,95 para 1000
        expoente += 3
        mantissa = valor / 10.0**expoente
        casas = max(0, digitos - 1 - int(math.floor(math.log10(abs(mantissa)))))
        texto = f"{mantissa:.{casas}f}"
    texto = _com_o_sinal(texto if completo else _sem_os_zeros(texto)).replace(".", decimal)
    return f"{texto} {PREFIXO_DO_EXPOENTE[expoente]}{unidade}".strip()


formatar_medida = partial(formatar_si, completo=True)
"""O :func:`formatar_si` com todos os algarismos: o da célula de uma tabela, comparada com as de cima e de baixo."""


def _sem_os_zeros(texto: str) -> str:
    return texto.rstrip("0").rstrip(".") if "." in texto else texto


def formatar_com_incerteza(valor: float, expandida: float, unidade: str = "") -> str:
    """``valor ± expandida`` com o mesmo prefixo e as mesmas casas: a expandida com dois algarismos significativos, e o valor
    até a última casa dela. ``formatar_com_incerteza(2.00104, 0.00138, "V") == "2,0010 ± 0,0014 V"``."""
    if not (math.isfinite(valor) and math.isfinite(expandida) and expandida > 0):
        return formatar_si(valor, unidade)
    prefixo = not unidade or aceita_prefixos(unidade)
    expoente = expoente_de_engenharia(max(abs(valor), expandida)) if prefixo else 0
    v, u = valor / 10.0**expoente, expandida / 10.0**expoente
    casas = max(0, 1 - math.floor(math.log10(u)))
    if float(f"{u:.{casas}f}") >= 10.0 ** (2 - casas):  # 0,0998 arredonda para 0,10: uma casa a menos
        casas = max(0, casas - 1)
    texto = _com_o_sinal(f"{v:.{casas}f} ± {u:.{casas}f}").replace(".", _separador)
    return f"{texto} {PREFIXO_DO_EXPOENTE[expoente] if prefixo else ''}{unidade}".strip()


def _sem_prefixo(valor: float, digitos: int, decimal: str, completo: bool = False) -> str:
    """``digitos`` algarismos significativos, sem prefixo (em notação científica fora de 10⁻⁴ a 10⁹)."""
    ordem = int(math.floor(math.log10(abs(valor))))
    if not -4 <= ordem < 9:
        mantissa, expoente = f"{valor:.{max(0, digitos - 1)}e}".split("e")
        return f"{_com_o_sinal(_sem_os_zeros(mantissa)).replace('.', decimal)}e{int(expoente)}"
    texto = f"{valor:.{max(0, digitos - 1 - ordem)}f}"
    return _com_o_sinal(texto if completo else _sem_os_zeros(texto)).replace(".", decimal)


UNIDADES_DE_BYTES = ("B", "KiB", "MiB", "GiB", "TiB")


def formatar_bytes(tamanho: float, decimal: str | None = None) -> str:
    """Um tamanho em bytes nas unidades binárias, com até três algarismos: "512 B", "1,5 MiB", "12 GiB"."""
    valor, i = float(tamanho), 0
    while abs(valor) >= 1024 and i < len(UNIDADES_DE_BYTES) - 1:
        valor /= 1024
        i += 1
    texto = f"{valor:.0f}" if i == 0 or abs(valor) >= 10 else f"{valor:.1f}".rstrip("0").rstrip(".")
    return f"{texto.replace('.', decimal or _separador)} {UNIDADES_DE_BYTES[i]}"


def formatar_duracao(segundos: float, decimal: str | None = None) -> str:
    """Uma duração legível: "4,2 s", "12 min 30 s", "1 h 02", "26 h 40". ``—`` para o que não é número."""
    decimal = decimal or _separador
    if not math.isfinite(segundos) or segundos < 0:
        return "—"
    if segundos < 60:
        texto = f"{segundos:.3g}" if segundos < 10 else f"{segundos:.0f}"
        return f"{texto.replace('.', decimal)} s"
    inteiros = round(segundos)
    if inteiros < 3600:
        minutos, resto = divmod(inteiros, 60)
        return f"{minutos} min {resto:02d} s" if resto else f"{minutos} min"
    horas, resto = divmod(inteiros, 3600)
    return f"{horas} h {resto // 60:02d}"


def formatar_data_hora(iso: str, fuso: datetime.tzinfo | None = None) -> str:
    """Um instante em ISO 8601 (o ``timestamp_iso_utc`` do cabeçalho) na data e na hora locais, com o fuso:
    "28/11/2026 18:10:25 (UTC−03:00)". ``fuso``: o local, se ``None``. Um texto que não é uma data volta como veio
    (o cabeçalho corrompido já vira um texto explicativo)."""
    try:
        instante = datetime.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return iso
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=datetime.UTC)
    local = instante.astimezone(fuso)
    deslocamento = local.utcoffset() or datetime.timedelta(0)
    minutos = int(deslocamento.total_seconds() // 60)
    sinal = "+" if minutos >= 0 else "−"
    return f"{local:%d/%m/%Y %H:%M:%S} (UTC{sinal}{abs(minutos) // 60:02d}:{abs(minutos) % 60:02d})"
