"""CLI de ``scripts/medir_fase.py``: a resposta em frequência da cadeia (magnitude E fase) por capturas de onda quadrada.

A medida está em ``fase_quadrada``; aqui ficam a leitura das capturas, as duas passadas (o modelo de partida e o
ajustado), o ajuste do 2ª ordem, com ou sem um polo real a mais (o BIC decide), em três versões (conjunto, só
magnitude e só fase: a comparação é o teste da fase mínima), o CSV, o gráfico e o perfil de sonda com a fase. Traduz ``ErroUso`` -> ``parser.error`` e ``ErroSHAN`` -> ``Erro: ...``.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import math
import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import cast

import numpy as np

from .analise_razao import executar_razao
from .ancora_perfil import (
    AjusteAncora,
    ajustar_a_ancora,
    curva_ancorada,
    pontos_combinados,
    relatar_ancora,
    resumo_da_ancora,
)
from .cabecalho import ler_cabecalho
from .calibracao_sonda import PontoPerfil, resumir_resposta
from .constantes import GRANDEZA_CORRENTE
from .erros import ErroSHAN, ErroUso
from .escrita_perfil import gerar_grafico_bode, gravar_perfil_validado
from .fase_quadrada import (
    AMOSTRAS_POR_BLOCO,
    F0_PADRAO_HZ,
    FRACAO_DA_NYQUIST,
    PISO_SISTEMATICO_LSB,
    POLO_INICIAL_HZ,
    Q_PADRAO,
    TOLERANCIA_F1_ENTRADA,
    AjusteFase,
    PontosAbsolutos,
    RespostaCombinada,
    RespostaQuadrada,
    ajustar_segunda_ordem,
    combinar_em_grade,
    costurar,
    desvio_da_quadrada_ideal,
    dividir_pela_entrada,
    fase_absoluta,
    fase_do_modelo,
    h_segunda_ordem,
    medir_quadrada,
)
from .osciloscopio import ler_forma_de_onda
from .perfil_complexo import PerfilComplexo, ler_perfil_complexo
from .registro import configurar_logging_cli
from .sonda import carregar_perfil_sonda

log = logging.getLogger(__name__)

INICIO_PADRAO_MS = 0.2  # o transitório de troca de faixa do ADC (T0): ~80 µs
COLUNAS_CSV = [
    "arquivo",
    "fs_hz",
    "f1_hz",
    "duty_desvio",
    "blocos",
    "n",
    "freq_hz",
    "amplitude_lsb",
    "ganho_rel",
    "ganho_rel_db",
    "sigma_db",
    "fase_rel_graus",
    "fase_min_graus",
    "sigma_graus",
    "snr_db",
    "contaminacao_db",
    "usado",
    "motivo",
    "entrada",
]
COLUNAS_CSV_GRADE = [
    "freq_hz",
    "ganho_db",
    "sigma_db",
    "fase_graus",
    "sigma_graus",
    "harmonicos",
    "chi2_ganho",
    "chi2_fase",
]
CHI2_INCOERENTE = 3.0  # χ² mediano das faixas acima disso: as capturas discordam além das incertezas
DELTA_BIC_DO_POLO = 10.0  # o polo real a mais entra quando baixa o BIC em mais que isso (evidência "muito forte")
_RE_F1_NA_DESCRICAO = re.compile(r"quadrada\s+f=([0-9.]+)\s*Hz", re.IGNORECASE)
_RE_F1_NO_NOME = re.compile(r"(?<![0-9.])([0-9]+(?:\.[0-9]+)?)Hz")
F0_PLANO_HZ = 1e12  # o modelo da entrada no osciloscópio: plano (a ponta e ele têm ~1000x a banda da cadeia)
PISO_RELATIVO_ENTRADA = 1e-6  # piso por harmônico da entrada, relativo à fundamental (num sinal de dois níveis, a não
# linearidade do osciloscópio só pesa nas bordas, fora da banda: sobra o ruído)


def montar_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="medir_fase.py",
        description="Magnitude e FASE da cadeia (sonda + frontend + ADS8688) a partir de capturas de onda quadrada, "
        "sem osciloscópio: a fase de cada harmônico ímpar menos n vezes a da fundamental não depende do "
        "instante da captura (S2, docs/improvement-proposals.md). Ajusta o passa-baixa de 2ª ordem pela "
        "magnitude, pela fase e pelas duas, e pode gravar um perfil de sonda com a fase.",
        epilog="Ex.: uv run scripts/medir_fase.py $DIA/CAL_*/F_*_f20.48_*.bin --entrada $DIA/CAL_*/ref_*.csv "
        "--csv fase.csv --plot fase.png --perfil-base scripts/sondas/cadeia_tensao_312k.json "
        "--saida-perfil scripts/sondas/cadeia_tensao_fase.json",
    )
    p.add_argument("arquivos", nargs="+", type=Path, help="Capturas .bin (cabeçalho v5+) de uma quadrada simétrica.")
    p.add_argument("--canal", type=int, help="Canal com a quadrada (padrão: o único, ou o último da captura).")
    p.add_argument(
        "--f1",
        type=float,
        metavar="HZ",
        help="Frequência aproximada da quadrada (padrão: 'quadrada f=...Hz' na descrição da captura, ou o "
        "maior pico do espectro).",
    )
    p.add_argument(
        "--inicio-ms",
        type=float,
        default=INICIO_PADRAO_MS,
        help=f"Pula o começo da captura (padrão: {INICIO_PADRAO_MS} ms, o transitório de troca de faixa).",
    )
    p.add_argument("--max-segundos", type=float, help="Usa só os primeiros N segundos de cada captura.")
    p.add_argument("--freq-max", type=float, metavar="HZ", help="Maior frequência medida (padrão: 95 %% da Nyquist).")
    p.add_argument(
        "--amostras-por-bloco",
        type=int,
        default=AMOSTRAS_POR_BLOCO,
        help="Amostras de cada bloco da média coerente (padrão: %(default)s; capturas curtas: 4 blocos).",
    )
    p.add_argument(
        "--piso-sistematico",
        type=float,
        default=PISO_SISTEMATICO_LSB,
        metavar="LSB",
        help="Piso de erro por harmônico, em LSB (o INL do ADC; padrão: %(default)s). Pesa os harmônicos "
        "fracos; o χ² entre capturas, no fim, diz se ele está certo (~1).",
    )
    p.add_argument(
        "--piso-fixo",
        action="store_true",
        help="Não sobe o --piso-sistematico para o que as variantes de amplitude/offset mostram.",
    )
    p.add_argument(
        "--por-decada",
        type=int,
        default=20,
        help="Faixas por década da grade combinada (a do perfil e do gráfico; padrão: %(default)s).",
    )
    p.add_argument(
        "--modelo-inicial",
        default=f"{F0_PADRAO_HZ:g},{Q_PADRAO:g}",
        metavar="F0,Q",
        help="2ª ordem de partida, só para desenrolar a fase e prever o aliasing (padrão: o do T3, %(default)s).",
    )
    p.add_argument(
        "--polo",
        choices=("auto", "sim", "nao"),
        default="auto",
        help="Um polo real a mais no modelo (o da cadeia além do 2ª ordem do ADS8688: no T3f, ~800 kHz). "
        f"auto: entra se baixar o BIC em mais de {DELTA_BIC_DO_POLO:g} (padrão); sim/nao: sempre/nunca.",
    )
    p.add_argument("--csv", type=Path, help="Grava um ponto por harmônico (usados e descartados, com o motivo).")
    p.add_argument("--plot", type=Path, help="Grava o diagrama de Bode medido, com o ajuste (PNG/PDF).")
    p.add_argument(
        "--perfil-base",
        type=Path,
        help="Perfil de sonda (.json) do qual vêm a calibração do ADC, o --ganho e os pontos abaixo da "
        "menor frequência medida. Pede --saida-perfil.",
    )
    p.add_argument("--saida-perfil", type=Path, help="Grava o perfil com a fase (cada ponto ganha 'fase_rad').")
    p.add_argument("--id", help="Id do perfil gravado (padrão: o nome do arquivo de --saida-perfil).")
    g = p.add_argument_group(
        "a entrada medida (osciloscópio)",
        "Sem --entrada, a análise supõe a quadrada IDEAL na entrada (só o duty fora do lugar): a borda do gerador entra "
        "como se fosse da cadeia, e uma corrente quadrada (que a indutância da carga e o gerador arredondam) não serve. "
        "Com --entrada, cada harmônico da captura é dividido pelo da forma de onda da entrada, salva pelo osciloscópio "
        "(THDP0200 na tensão, TCP0030A na corrente), e a forma da entrada não importa: só precisa ser a mesma (o gerador "
        "parado na mesma quadrada; as capturas não precisam ser simultâneas). Uma por quadrada, de preferência no modo "
        "Hi Res, com 100 períodos ou mais e 2 MS/s ou mais.",
    )
    g.add_argument(
        "--entrada",
        nargs="+",
        type=Path,
        metavar="ARQUIVO",
        help="Formas de onda da entrada (.csv/.m/.mat/.txt), uma por quadrada. Cada captura usa a de mesma "
        "f₁; com várias (as variantes de amplitude e offset), a do nome ref_<entrada>, com a <entrada> "
        "do nome da captura (ex.: ref_quadrada6912Hz16Vpp+2V.csv).",
    )
    g.add_argument(
        "--osc-var", metavar="NOME[:COL]", help="Variável (ou coluna) com a forma de onda (padrão: detectada)."
    )
    g.add_argument("--osc-tempo", metavar="NOME", help="Variável com o vetor de tempo (padrão: detectada).")
    g.add_argument("--osc-fs", type=float, metavar="HZ", help="Taxa do osciloscópio, se o arquivo não a traz.")
    d = p.add_argument_group(
        "dois canais ao mesmo tempo (a razão; opcional)",
        "Com --canal-referencia, cada captura tem DOIS canais com a mesma onda ao mesmo tempo (o coletar.sh calibrar "
        "--canal-referencia): o medido (--canal) e o de referência. A razão entre eles em cada harmônico é H/H_ref, "
        "com a fase absoluta, qualquer que seja a forma da entrada, sem modelo e sem fase mínima (o atraso de "
        "1/taxa total entre os canais da varredura é descontado). Na sonda de corrente: o TC no canal medido e a "
        "tensão num resistor do laço, pelo divisor, no de referência. Com --perfil-referencia (o perfil com fase do "
        "canal de referência) e --resistencia ou --shunt, sai a resposta absoluta do canal medido e, com --ganho e "
        "--saida-perfil, o perfil dele com a fase. Vai até ~95 kHz (com dois canais, a Nyquist é a metade); com "
        "--separadas, até ~190 kHz. Com --ancora (um perfil absoluto da mesma sonda, de outra sessão), K e o atraso "
        "saem dele na sobreposição, e o perfil gravado usa os pontos dele até --ancora-ate e os desta análise acima.",
    )
    d.add_argument("--canal-referencia", type=int, metavar="N", help="O canal de referência (liga este modo).")
    d.add_argument(
        "--separadas",
        nargs="+",
        type=Path,
        metavar="ARQUIVO",
        help="Capturas de UM canal (o medido sozinho e o de referência sozinho, uma de cada por quadrada, uma "
        "logo depois da outra, o gerador parado), à taxa inteira: a razão sai até 95 %% da Nyquist "
        "delas. Cada par precisa de uma captura de dois canais da mesma quadrada entre as posicionais "
        "(a fase e o módulo da fundamental vêm dela). Os harmônicos que ela também mede ficam com ela; "
        "a diferença entre os dois métodos ali é a conferência.",
    )
    d.add_argument(
        "--atraso-entre-canais-us",
        type=float,
        metavar="US",
        help="Quanto o canal medido é amostrado depois do de referência (padrão: a diferença das posições "
        "na varredura ÷ a taxa total; ex.: canal 0 medido e 1 referência a 400 kS/s: −2,5 µs).",
    )
    d.add_argument(
        "--diafonia",
        nargs="+",
        type=Path,
        metavar="ARQUIVO",
        help="Capturas da mesma montagem com o canal medido sem sinal próprio (o condutor fora da garra do "
        "TC): o vazamento da referência nele, subtraído da razão.",
    )
    d.add_argument(
        "--perfil-referencia",
        type=Path,
        metavar="PERFIL",
        help="O perfil COM fase do canal de referência (o do medir_fase.py, ex.: cadeia_tensao_fase.json), "
        "na faixa das capturas.",
    )
    d.add_argument(
        "--ganho-referencia",
        type=float,
        metavar="G",
        help="O --ganho nominal do canal de referência (padrão: o gravado no --perfil-referencia).",
    )
    d.add_argument(
        "--resistencia",
        type=float,
        metavar="OHMS",
        help="O resistor do laço, puramente resistivo (medido a 4 fios; um de fio é indutivo: use --shunt).",
    )
    d.add_argument(
        "--shunt", type=Path, metavar="CSV", help="A impedância Z(f) do resistor do laço (o medir_shunt.py)."
    )
    d.add_argument("--espiras", type=int, default=1, help="Espiras do laço pela sonda (padrão: %(default)s).")
    d.add_argument(
        "--ganho",
        type=float,
        metavar="G",
        help="O --ganho nominal do canal medido (o do adc_tool; no canal de corrente, 19.65 = 1 ÷ 50,9 mV/A): o perfil "
        "é relativo a ele.",
    )
    c = p.add_argument_group("conferências do método de um canal (opcional)")
    c.add_argument(
        "--passa-alta",
        action="store_true",
        help="Ajusta também um passa-alta de 1ª ordem (o de um TC em baixa frequência) e diz o atraso "
        "aparente que ele faria na âncora de fase mínima. Só relata: o perfil não muda.",
    )
    c.add_argument(
        "--ancora",
        type=Path,
        metavar="PERFIL",
        help="Um perfil com a fase ABSOLUTA da mesma cadeia (o da razão de dois canais): K e o atraso da "
        "curva saem dele, na sobreposição, e o perfil gravado usa os pontos dele até --ancora-ate e os "
        "da curva acima. Dispensa o --perfil-base.",
    )
    c.add_argument(
        "--ancora-ate",
        type=float,
        metavar="HZ",
        help="Até onde valem os pontos da âncora no perfil (padrão: até o fim dela).",
    )
    p.add_argument(
        "--ganho-baixa-frequencia",
        type=float,
        metavar="K",
        help="Ganho da cadeia em baixa frequência (o 'K' do 2ª ordem), que a quadrada não mede (ela é "
        "relativa). Padrão: a mediana dos pontos do --perfil-base abaixo de 1 kHz. O T2 (DC, Fluke) dá "
        "0,051554 x 19,357 = 0,99795.",
    )
    return p


def _analisar_modelo(texto: str) -> tuple[float, float]:
    try:
        f0, q = (float(v) for v in texto.split(","))
    except ValueError:
        raise ErroUso(f"--modelo-inicial espera 'F0,Q' (ex.: 24165,0.5288), recebeu '{texto}'.") from None
    if not (f0 > 0 and q > 0):
        raise ErroUso("--modelo-inicial precisa de F0 e Q positivos.")
    return f0, q


def ler_quadrada(
    caminho: Path, args: argparse.Namespace
) -> tuple[np.ndarray, float, float | None, str, float | None, int | None]:
    """(sinal do canal em LSB, fs do canal, f₁ de dica, descrição curta, faixa total do ADC no canal em V, grandeza)."""
    cab = ler_cabecalho(caminho)
    if cab is None or not cab.crc32_valido:
        raise ErroSHAN(f"'{caminho.name}' sem cabeçalho válido: a taxa e o canal vêm dele.")
    fs_total = cab.frequencia_pru_hz or float(cab.frequencia_hz)
    nc = max(cab.num_canais, 1)
    canais = list(cab.lista_canais[:nc])
    canal = args.canal if args.canal is not None else canais[-1]
    if canal not in canais:
        raise ErroSHAN(f"'{caminho.name}': canal {canal} não está na captura (canais {canais}).")
    fs = fs_total / nc
    bruto = np.memmap(caminho, dtype="<u2", mode="r", offset=cab.tamanho_cabecalho)
    sinal = bruto[canais.index(canal) :: nc]
    inicio = int(round(args.inicio_ms * 1e-3 * fs))
    fim = len(sinal) if args.max_segundos is None else min(len(sinal), inicio + int(args.max_segundos * fs))
    if fim - inicio < 1000:
        raise ErroSHAN(f"'{caminho.name}': curta demais ({fim - inicio} amostras).")
    dica = args.f1
    if dica is None:
        m = _RE_F1_NA_DESCRICAO.search(cab.descricao or "")
        dica = float(m.group(1)) if m else None
    rotulo = f"{fs / 1e3:g} kS/s" + (" (SPI rápido)" if cab.spi_rapido else "")
    faixa = cab.faixa_total_v(canais.index(canal))
    grandezas = cab.grandeza_por_canal or ()
    grandeza = int(grandezas[canais.index(canal)]) if len(grandezas) > canais.index(canal) else None
    return np.asarray(sinal[inicio:fim], dtype=np.float64), fs, dica, rotulo, faixa, grandeza


def _token_da_entrada(caminho: Path) -> str:
    """'ref_quadrada6912Hz16Vpp+2V.csv' -> 'quadrada6912Hz16Vpp+2V' (o nome da entrada, como nas capturas)."""
    nome = caminho.stem
    return re.sub(r"^ref[_-]", "", nome, flags=re.IGNORECASE)


def medir_entradas(
    caminhos: list[Path], args: argparse.Namespace, freq_max: float
) -> list[tuple[Path, RespostaQuadrada]]:
    """Cada forma de onda da entrada (do osciloscópio) medida como uma quadrada por um modelo plano, até ``freq_max``
    (a maior frequência das capturas), sem previsão de aliasing."""
    medidas = []
    for caminho in caminhos:
        onda = ler_forma_de_onda(caminho, args.osc_var, args.osc_tempo, args.osc_fs)
        x = np.asarray(onda.valores, dtype=np.float64)
        m = _RE_F1_NO_NOME.search(_token_da_entrada(caminho))
        amplitude = (np.percentile(x, 99) - np.percentile(x, 1)) / 2 * 4 / math.pi  # ~a da fundamental
        try:
            r = medir_quadrada(
                x,
                onda.fs,
                float(m.group(1)) if m else None,
                F0_PLANO_HZ,
                Q_PADRAO,
                freq_max,
                args.amostras_por_bloco,
                PISO_RELATIVO_ENTRADA * amplitude,
                prever_aliasing=False,
            )
        except ErroSHAN as e:
            raise ErroSHAN(f"entrada '{caminho.name}': {e}") from None
        dev_db, dev_graus, ate = desvio_da_quadrada_ideal(r)
        log.info(
            f"Entrada {caminho.name} ({onda.fs / 1e6:g} MS/s, {len(x) / onda.fs * 1e3:.0f} ms): f₁ = {r.f1_hz:.4f} Hz, "
            f"duty 50 ± {100 * r.duty_desvio:.4f} %, {int(r.usado.sum())} de {len(r)} harmônicos ímpares; contra a "
            f"quadrada ideal, até {dev_db:.3f} dB e {dev_graus:.3f}° (até {ate / 1e3:.1f} kHz)"
        )
        medidas.append((caminho, r))
    return medidas


def casar_entradas(
    caminhos: list[Path], medidas: list[RespostaQuadrada], entradas: list[tuple[Path, RespostaQuadrada]]
) -> list[tuple[Path, RespostaQuadrada]]:
    """A entrada de cada captura: a de mesma f₁ e, entre várias (as variantes de amplitude e offset da mesma f₁), a
    de nome ref_<entrada>, com a <entrada> do nome da captura. Toda captura precisa da sua (misturar capturas com e sem
    a referência daria duas convenções numa curva só)."""
    saida = []
    for caminho, r in zip(caminhos, medidas):
        mesma_f1 = [(c, e) for c, e in entradas if abs(e.f1_hz / r.f1_hz - 1) <= TOLERANCIA_F1_ENTRADA]
        pedacos = set(caminho.stem.split("_"))
        pelo_nome = [(c, e) for c, e in mesma_f1 if _token_da_entrada(c) in pedacos]
        if len(pelo_nome) == 1:
            saida.append(pelo_nome[0])
        elif len(mesma_f1) == 1:
            saida.append(mesma_f1[0])
        elif not mesma_f1:
            raise ErroSHAN(
                f"'{caminho.name}' (f₁ = {r.f1_hz:.2f} Hz) não tem a entrada medida em --entrada: toda "
                "captura precisa da sua (ou nenhuma, sem --entrada)."
            )
        else:
            raise ErroSHAN(
                f"'{caminho.name}': {len(mesma_f1)} entradas com f₁ = {r.f1_hz:.2f} Hz "
                f"({', '.join(c.name for c, _ in mesma_f1)}); nomeie cada uma ref_<entrada>, com a <entrada> "
                "do nome da captura (ex.: ref_quadrada6912Hz16Vpp+2V.csv)."
            )
    return saida


def _medir_todas(
    entradas,
    f0: float,
    q: float,
    polo: float,
    args: argparse.Namespace,
    casadas: list[tuple[Path, RespostaQuadrada]] | None = None,
) -> list[RespostaQuadrada]:
    medidas = [
        medir_quadrada(sinal, fs, dica, f0, q, args.freq_max, args.amostras_por_bloco, args.piso_sistematico, polo)
        for sinal, fs, dica, _ in entradas
    ]
    if casadas is None:
        return medidas
    return [dividir_pela_entrada(r, e, f0, q, polo, c.name) for r, (c, e) in zip(medidas, casadas)]


def _conferir_passa_alta(medidas: list[RespostaQuadrada], melhor: AjusteFase, ancora) -> None:
    com_polo = math.isfinite(melhor.polo_hz)
    com = ajustar_segunda_ordem(
        medidas,
        True,
        True,
        melhor.f0_hz,
        melhor.q,
        com_polo,
        melhor.polo_hz if com_polo else POLO_INICIAL_HZ,
        com_passa_alta=True,
    )
    f1 = min(r.f1_hz for r in medidas)
    # a parte linear em n do adiantamento (n·atan(fc/f₁)) o erro da fundamental, tirado por captura, já absorve; o que
    # fica na curva sem o passa-alta no modelo é a curvatura, a maior no 3º harmônico da quadrada mais lenta
    curvatura = math.degrees(math.atan(com.passa_alta_hz / (3 * f1)))
    texto = (
        f"Passa-alta (conferência; o perfil não muda): fc = {com.passa_alta_hz:.3f} ± {com.sigma_passa_alta_hz:.3f} Hz, "
        f"ΔBIC = {melhor.bic - com.bic:+.1f}; sem ele no modelo, a fase da curva fica até ~{curvatura:.3f}° adiantada "
        f"nos harmônicos mais baixos (em {3 * f1:.0f} Hz), e cai com 1/f (a parte linear, o erro da fundamental de "
        "cada captura já tira)"
    )
    if ancora is not None:
        texto += f"; a âncora achou um atraso de {ancora.atraso_s * 1e6:+.4f} µs"
    log.info(texto)


def _avisar_da_corrente(com_entrada: bool) -> None:
    if not com_entrada:
        log.warning(
            "Canal de CORRENTE sem --entrada: a corrente quadrada não é a ideal (a indutância da carga e a "
            "saída do gerador arredondam as bordas), e o que ela tem de diferente entraria como se fosse da "
            "sonda. Meça a corrente com a TCP0030A no osciloscópio, uma forma de onda por quadrada, e passe "
            "--entrada."
        )
    log.warning(
        "Canal de corrente: o modelo passa-baixa não tem o passa-alta do TC. A parte linear do adiantamento "
        "dele o erro da fundamental de cada captura já tira; sobra uma curvatura nos harmônicos mais baixos "
        "(--passa-alta a mede). Para a fase entre tensão e corrente, use a razão de dois canais "
        "(--canal-referencia), e --ancora para levar esta curva ao perfil dela."
    )


def _freq_menos_3db(f0: float, q: float, polo: float = math.inf) -> float:
    from scipy.optimize import brentq

    return float(brentq(lambda f: float(abs(h_segunda_ordem(f, f0, q, polo)) ** 2 - 0.5), f0 * 1e-3, f0 * 1e3))


def _texto_do_polo(a: AjusteFase) -> str:
    return f"   polo em {a.polo_hz / 1e3:.0f} ± {a.sigma_polo_hz / 1e3:.0f} kHz" if math.isfinite(a.polo_hz) else ""


def _escolher_polo(sem: AjusteFase, com: AjusteFase, modo: str) -> bool:
    """Com ou sem o polo real a mais: pelo BIC (χ² + k·ln N), ou o que o --polo mandar."""
    delta = sem.bic - com.bic
    if not math.isfinite(com.polo_hz):
        texto = "o ajuste com o polo o levou ao infinito"
    else:
        texto = (
            f"polo em {com.polo_hz / 1e3:.0f} ± {com.sigma_polo_hz / 1e3:.0f} kHz, χ²red {sem.chi2_reduzido:.2f} → "
            f"{com.chi2_reduzido:.2f}, resíduos {sem.residuo_db:.4f} → {com.residuo_db:.4f} dB e "
            f"{sem.residuo_graus:.3f} → {com.residuo_graus:.3f}°"
        )
    usar = math.isfinite(com.polo_hz) and (modo == "sim" or (modo == "auto" and delta > DELTA_BIC_DO_POLO))
    log.info(
        f"Polo real a mais: {texto}; ΔBIC = {delta:+.1f} → {'COM' if usar else 'sem'} o polo"
        + ("" if modo == "auto" else f" (--polo {modo})")
    )
    return usar


def _relatar(
    caminhos: list[Path], rotulos: list[str], medidas: list[RespostaQuadrada], ajustes: list[AjusteFase]
) -> None:
    for caminho, rotulo, r in zip(caminhos, rotulos, medidas):
        fora = [f"{int(n)}: {m}" for n, m in zip(r.n, r.motivo) if m]
        log.info(
            f"{caminho.name} ({rotulo}{', ÷ ' + r.entrada if r.entrada else ''}): f₁ = {r.f1_hz:.4f} Hz, "
            f"duty 50 ± {100 * r.duty_desvio:.4f} % "
            f"(± {100 * r.sigma_duty:.4f}), {r.blocos} blocos, {int(r.usado.sum())} de {len(r)} harmônicos ímpares "
            f"até {r.freq_hz[-1] / 1e3:.1f} kHz; SNR de {np.min(r.snr_db[r.usado]):.0f} a "
            f"{np.max(r.snr_db[r.usado]):.0f} dB"
            + (f"; fora: {', '.join(fora[:6])}{' ...' if len(fora) > 6 else ''}" if fora else "")
        )
    log.info(
        "Ajuste do passa-baixa de 2ª ordem H(s) = K ω0² / (s² + (ω0/Q) s + ω0²)"
        + (" vezes o polo real 1 / (1 + s/ωp):" if math.isfinite(ajustes[0].polo_hz) else ":")
    )
    for a in ajustes:
        log.info(
            f"  {a.nome:13s} f0 = {a.f0_hz:9.1f} ± {a.sigma_f0_hz:5.1f} Hz   Q = {a.q:.4f} ± {a.sigma_q:.4f}"
            f"{_texto_do_polo(a)}   −3 dB em {_freq_menos_3db(a.f0_hz, a.q, a.polo_hz) / 1e3:.2f} kHz   "
            f"resíduos {a.residuo_db:.4f} dB e {a.residuo_graus:.3f}°   χ²red {a.chi2_reduzido:.2f} "
            f"({a.n_pontos} resíduos)"
        )
    so_mag, so_fase = ajustes[1], ajustes[2]
    df0 = (so_fase.f0_hz - so_mag.f0_hz) / math.hypot(so_fase.sigma_f0_hz, so_mag.sigma_f0_hz)
    dq = (so_fase.q - so_mag.q) / math.hypot(so_fase.sigma_q, so_mag.sigma_q)
    if max(abs(df0), abs(dq)) <= 3:
        log.info(
            f"  A fase e a magnitude dão o mesmo filtro (f0 a {df0:+.1f} σ, Q a {dq:+.1f} σ): a cadeia se comporta "
            "como o modelo, de FASE MÍNIMA, e a fase do perfil pode vir do modelo ou da medida."
        )
    else:
        log.warning(
            f"  A fase e a magnitude NÃO dão o mesmo filtro (f0 a {df0:+.1f} σ, Q a {dq:+.1f} σ): há algo "
            "além do modelo de fase mínima (um polo ou zero a mais, ou um erro de medida). Use a fase "
            "medida, não a do modelo."
        )


def _residuos_da_grade(c: RespostaCombinada, f0: float, q: float, polo: float) -> tuple[np.ndarray, np.ndarray]:
    return (
        c.ln_ganho - np.log(np.abs(h_segunda_ordem(c.freq_hz, f0, q, polo))),
        c.fase_rad - fase_do_modelo(c.freq_hz, f0, q, polo),
    )


def _relatar_coerencia(
    absolutos: list[PontosAbsolutos],
    combinada: RespostaCombinada,
    f0: float,
    q: float,
    polo: float,
    por_decada: int,
    piso_usado: float,
) -> None:
    """Três conferências: os pontos de cada faixa concordam (χ²)? as duas taxas dão a mesma curva? a mesma f₁ em
    amplitudes diferentes dá a mesma resposta (linearidade: o INL do ADC pesaria na menor)?"""
    chi_ln, chi_fa = np.nanmedian(combinada.chi2_ln), np.nanmedian(combinada.chi2_fase)
    texto = (
        f"Grade combinada: {len(combinada.freq_hz)} faixas de {combinada.freq_hz[0]:.0f} Hz a "
        f"{combinada.freq_hz[-1] / 1e3:.1f} kHz; incerteza mediana {8.6859 * np.median(combinada.sigma_ln):.4f} dB e "
        f"{math.degrees(np.median(combinada.sigma_fase)):.3f}°; χ² mediano entre as capturas {chi_ln:.2f} "
        f"(ganho) e {chi_fa:.2f} (fase)"
    )
    if max(chi_ln, chi_fa) > CHI2_INCOERENTE:
        log.warning(
            texto + ": as capturas discordam além das incertezas. Suba o --piso-sistematico, ou confira o "
            "duty e a linearidade (abaixo)."
        )
    else:
        log.info(texto)
    grupos: dict[float, list[PontosAbsolutos]] = {}
    for a in absolutos:
        grupos.setdefault(round(a.medida.fs_hz), []).append(a)
    if len(grupos) == 2:
        (fs_a, ga), (fs_b, gb) = sorted(grupos.items())
        ca, cb = combinar_em_grade(ga, f0, q, por_decada, polo), combinar_em_grade(gb, f0, q, por_decada, polo)
        lo, hi = max(ca.freq_hz[0], cb.freq_hz[0]), min(ca.freq_hz[-1], cb.freq_hz[-1])
        sel = (ca.freq_hz >= lo) & (ca.freq_hz <= hi)
        if np.sum(sel) >= 3:
            ra_ln, ra_fa = _residuos_da_grade(ca, f0, q, polo)
            rb_ln, rb_fa = _residuos_da_grade(cb, f0, q, polo)
            d_ln = ra_ln[sel] - np.interp(np.log(ca.freq_hz[sel]), np.log(cb.freq_hz), rb_ln)
            d_fa = ra_fa[sel] - np.interp(np.log(ca.freq_hz[sel]), np.log(cb.freq_hz), rb_fa)
            log.info(
                f"{fs_a / 1e3:g} kS/s × {fs_b / 1e3:g} kS/s: diferença rms de {8.6859 * np.sqrt(np.mean(d_ln**2)):.4f} "
                f"dB e {math.degrees(np.sqrt(np.mean(d_fa**2))):.3f}° em {int(np.sum(sel))} faixas em comum "
                "(a taxa e o SPI não mudam a cadeia analógica: deveria ser só o ruído)"
            )
    # As variantes da mesma quadrada (f₁ e taxa iguais, com outra amplitude ou outro offset): a resposta não pode mudar.
    # O que muda é o INL do ADC, que as bordas atravessam em outros códigos: o erro que ele faz numa frequência é o
    # mesmo para qualquer f₁ (não se vê comparando f₁ diferentes, nem some com captura mais longa); só a variação de
    # amplitude/offset o revela, e a média das variantes o reduz. O erro do INL na fundamental (|X₁| e arg X₁) sai antes,
    # como na costura.
    grupos_var: dict[tuple[int, float], list[RespostaQuadrada]] = {}
    for a in absolutos:
        grupos_var.setdefault((round(a.medida.fs_hz), round(a.medida.f1_hz, 1)), []).append(a.medida)
    for (fs, f1), membros in sorted(grupos_var.items()):
        if len(membros) < 2:
            continue
        comum = np.logical_and.reduce([m.usado for m in membros]) & (membros[0].n > 1)
        if np.sum(comum) < 3:
            continue
        d_ln, d_fa = _desvios_das_variantes(membros, comum)
        amp = np.array([m.amplitude[comum] for m in membros])
        piso = float(np.sqrt(np.mean((d_fa * amp) ** 2)) * math.sqrt(len(membros) / (len(membros) - 1)))
        variantes = ", ".join(f"{m.amplitude[0]:.0f} LSB em {m.nivel_medio - 32768:+.0f}" for m in membros)
        log.info(
            f"Variantes de f₁ = {f1:.1f} Hz a {fs / 1e3:g} kS/s ({variantes}): dispersão rms "
            f"{8.6859 * np.sqrt(np.mean(d_ln**2)):.4f} dB e {math.degrees(np.sqrt(np.mean(d_fa**2))):.3f}° "
            f"({int(np.sum(comum))} harmônicos); como piso por harmônico, ~{piso:.3f} LSB "
            f"(o --piso-sistematico usado é {piso_usado:g})"
        )


def _desvios_das_variantes(membros: list[RespostaQuadrada], comum: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(ln do ganho, fase) de cada variante menos a média delas, nos harmônicos em comum, sem o que a costura já tira
    de cada captura: o erro de |X₁| (um desvio constante do ln) e o de arg X₁ (n vezes um δ; ``_erro_da_fundamental``).
    Sobra o erro de cada harmônico, que é o que o piso descreve. Pesos ∝ amplitude² (σ da fase ∝ 1/amplitude)."""
    n = membros[0].n[comum].astype(float)
    ln = np.array([np.log(m.ganho_rel[comum]) for m in membros])
    fa = np.array([m.fase_rel_rad[comum] for m in membros])
    w = np.mean([m.amplitude[comum] for m in membros], axis=0) ** 2
    d_ln, d_fa = ln - ln.mean(axis=0), fa - fa.mean(axis=0)
    d_ln -= (d_ln @ w / np.sum(w))[:, None]
    d_fa -= ((d_fa * n) @ w / np.sum(w * n * n))[:, None] * n
    return d_ln, d_fa


def _piso_das_variantes(medidas: list[RespostaQuadrada]) -> float:
    """O piso por harmônico (LSB) que a dispersão entre variantes da mesma quadrada (f₁ e taxa iguais, outra amplitude
    ou outro offset) mostra: o maior entre os grupos; 0 sem variantes."""
    grupos: dict[tuple[int, float], list[RespostaQuadrada]] = {}
    for m in medidas:
        grupos.setdefault((round(m.fs_hz), round(m.f1_hz, 1)), []).append(m)
    maior = 0.0
    for membros in grupos.values():
        if len(membros) < 2:
            continue
        comum = np.logical_and.reduce([m.usado for m in membros]) & (membros[0].n > 1)
        if np.sum(comum) < 3:
            continue
        amp = np.array([m.amplitude[comum] for m in membros])
        d = _desvios_das_variantes(membros, comum)[1] * amp
        maior = max(maior, float(np.sqrt(np.mean(d**2)) * math.sqrt(len(membros) / (len(membros) - 1))))
    return maior


def _gravar_csv_grade(caminho: Path, c: RespostaCombinada) -> None:
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS_CSV_GRADE)
        w.writeheader()
        for i in range(len(c.freq_hz)):
            w.writerow(
                {
                    "freq_hz": f"{c.freq_hz[i]:.3f}",
                    "ganho_db": f"{8.685889638 * c.ln_ganho[i]:.5f}",
                    "sigma_db": f"{8.685889638 * c.sigma_ln[i]:.5f}",
                    "fase_graus": f"{math.degrees(c.fase_rad[i]):.4f}",
                    "sigma_graus": f"{math.degrees(c.sigma_fase[i]):.4f}",
                    "harmonicos": int(c.pontos[i]),
                    "chi2_ganho": f"{c.chi2_ln[i]:.3f}",
                    "chi2_fase": f"{c.chi2_fase[i]:.3f}",
                }
            )
    log.info(f"Grade combinada ({len(c.freq_hz)} faixas, K = 1) gravada em {caminho}")


def _gravar_csv(
    caminho_csv: Path, caminhos: list[Path], medidas: list[RespostaQuadrada], f0: float, q: float, polo: float
) -> None:
    caminho_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS_CSV)
        w.writeheader()
        for caminho, r in zip(caminhos, medidas):
            absoluta = fase_absoluta(r, f0, q, polo)
            for i in range(len(r)):
                w.writerow(
                    {
                        "arquivo": caminho.name,
                        "fs_hz": f"{r.fs_hz:.3f}",
                        "f1_hz": f"{r.f1_hz:.6f}",
                        "duty_desvio": f"{r.duty_desvio:.6f}",
                        "blocos": r.blocos,
                        "n": int(r.n[i]),
                        "freq_hz": f"{r.freq_hz[i]:.4f}",
                        "amplitude_lsb": f"{r.amplitude[i]:.4f}",
                        "ganho_rel": f"{r.ganho_rel[i]:.8f}",
                        "ganho_rel_db": f"{20 * math.log10(r.ganho_rel[i]):.5f}",
                        "sigma_db": f"{8.685889638 * r.sigma_ln_ganho[i]:.5f}",
                        "fase_rel_graus": f"{math.degrees(r.fase_rel_rad[i]):.4f}",
                        "fase_min_graus": f"{math.degrees(absoluta[i]):.4f}",
                        "sigma_graus": f"{math.degrees(r.sigma_fase_rad[i]):.4f}",
                        "snr_db": f"{r.snr_db[i]:.1f}",
                        "contaminacao_db": ""
                        if not math.isfinite(r.contaminacao_db[i])
                        else f"{r.contaminacao_db[i]:.1f}",
                        "usado": "sim" if r.usado[i] else "não",
                        "motivo": r.motivo[i],
                        "entrada": r.entrada,
                    }
                )
    log.info(f"{sum(len(r) for r in medidas)} harmônico(s) gravado(s) em {caminho_csv}")


def montar_perfil_com_fase(
    base: dict,
    combinada: RespostaCombinada,
    medidas: list[RespostaQuadrada],
    caminhos: list[Path],
    ajuste: AjusteFase,
    k_baixa: float,
    ident: str,
    faixa_v: float | None = None,
) -> dict:
    """Perfil de sonda no formato de sempre (``pontos`` com ``freq_hz``/``ganho``), um ponto por faixa da grade
    combinada (a média ponderada de todas as capturas), cada um com ``fase_rad`` e ``sigma_fase_rad``, e o bloco
    ``resposta_fase``. A magnitude é a da grade (K = 1) vezes K, o ganho em baixa frequência, que a quadrada não mede;
    abaixo da menor frequência medida, os pontos do perfil base, com a fase do modelo."""
    f0, q, polo = ajuste.f0_hz, ajuste.q, ajuste.polo_hz
    pontos = [
        (float(f), k_baixa * math.exp(float(ln)), float(fa), float(s_ln), float(s_fa))
        for f, ln, fa, s_ln, s_fa in zip(
            combinada.freq_hz, combinada.ln_ganho, combinada.fase_rad, combinada.sigma_ln, combinada.sigma_fase
        )
    ]
    menor = pontos[0][0]
    for p in sorted(base.get("pontos", []), key=lambda p: p["freq_hz"]):
        if p["freq_hz"] < menor / 1.05:
            fase = float(fase_do_modelo(np.array([p["freq_hz"]]), f0, q, polo)[0])
            pontos.append(
                (float(p["freq_hz"]), float(p["ganho"]), fase, 0.01 * float(p.get("desvio_pct", 0.0)), math.nan)
            )
    pontos.sort()

    perfil = {k: v for k, v in base.items() if k not in ("pontos", "faixa_freq_valida_hz", "resposta_fase")}
    perfil["id"] = ident
    perfil["data_calibracao"] = date.today().isoformat()
    perfil["pontos"] = [
        {
            "freq_hz": round(f, 4),
            "ganho": round(g, 7),
            "n": 1,
            "desvio_pct": round(100 * s_ln, 5),
            "fase_rad": round(fase, 7),
            **({} if not math.isfinite(s_fase) else {"sigma_fase_rad": round(s_fase, 7)}),
        }
        for f, g, fase, s_ln, s_fase in pontos
    ]
    perfil["faixa_freq_valida_hz"] = [pontos[0][0], pontos[-1][0]]
    adc = dict(perfil.get("calibracao_adc", {}))
    # a faixa e a referência são as destas capturas, não as do perfil base (o ganho e o formato, sim, são os dele)
    if any(r.entrada for r in medidas):
        adc["modo_referencia"] = (
            "ondas quadradas com a entrada medida pelo osciloscópio (--entrada); K do --ganho-baixa-frequencia"
        )
    else:
        adc["modo_referencia"] = "ondas quadradas (sem referência; K do --ganho-baixa-frequencia)"
    if faixa_v is not None:
        adc["faixa_v"] = {"sonda": faixa_v}
        adc["faixa_v_confiavel"] = {"sonda": True}
    adc["gerado_em"] = datetime.now(UTC).isoformat()
    adc["n_pontos"] = len(pontos)
    resumo = resumir_resposta([PontoPerfil(f, g, 1, 0.0) for f, g, *_ in pontos])
    if resumo is not None:
        adc["resposta_conjunto"] = {
            "ganho_baixa_frequencia": round(resumo.ganho_baixa_frequencia, 6),
            "freq_menos3db_hz": None if resumo.freq_menos3db_hz is None else round(resumo.freq_menos3db_hz, 1),
            "inclinacao_db_por_oitava": None
            if resumo.inclinacao_db_oitava is None
            else round(resumo.inclinacao_db_oitava, 2),
            "ganho_na_maior_frequencia_db": round(resumo.ganho_final_db, 2),
        }
    perfil["calibracao_adc"] = adc
    perfil["resposta_fase"] = {
        "metodo": "ondas quadradas: arg X_n − n·arg X_1 dos harmônicos ímpares, média coerente por blocos, "
        + ("divididos pelos da entrada medida no osciloscópio, " if any(r.entrada for r in medidas) else "")
        + "capturas costuradas pela de f1 mais baixa e combinadas numa grade logarítmica (scripts/medir_fase.py)",
        "fase": "a menos de um atraso puro, supondo fase mínima (nenhum atraso puro na cadeia analógica); o erro da fase "
        "medida da fundamental de cada captura (o INL do ADC) sai por regressão",
        "ganho": f"relativo ao ganho em baixa frequência, escalado por K = {k_baixa:g}",
        "k_baixa_frequencia": k_baixa,
        "capturas": [
            {
                "arquivo": c.name,
                "fs_hz": round(r.fs_hz, 3),
                "f1_hz": round(r.f1_hz, 6),
                "duty_desvio": round(r.duty_desvio, 7),
                "blocos": r.blocos,
                "harmonicos_usados": int(r.usado.sum()),
                "amplitude_fundamental_lsb": round(float(r.amplitude[0]), 1),
                **({"entrada": r.entrada} if r.entrada else {}),
            }
            for c, r in zip(caminhos, medidas)
        ],
        "segunda_ordem": {
            "f0_hz": round(f0, 2),
            "sigma_f0_hz": round(ajuste.sigma_f0_hz, 2),
            "q": round(q, 5),
            "sigma_q": round(ajuste.sigma_q, 5),
            "residuo_db": round(ajuste.residuo_db, 4),
            "residuo_graus": round(ajuste.residuo_graus, 4),
            "chi2_reduzido": round(ajuste.chi2_reduzido, 3),
            **(
                {}
                if not math.isfinite(polo)
                else {"polo_real_hz": round(polo, 0), "sigma_polo_real_hz": round(ajuste.sigma_polo_hz, 0)}
            ),
        },
    }
    return perfil


def main(argv: list[str] | None = None) -> int:
    parser = montar_parser()
    args = parser.parse_args(argv)
    configurar_logging_cli()
    try:
        f0, q = _analisar_modelo(args.modelo_inicial)
        if args.canal_referencia is not None:
            executar_razao(args, _RE_F1_NA_DESCRICAO, (f0, q, math.inf))
        else:
            _validar_um_canal(args)
            _executar_um_canal(args, f0, q)
    except ErroUso as e:
        parser.error(str(e))
    except ErroSHAN as e:
        log.error(str(e))
        return 1
    return 0


def _validar_um_canal(args: argparse.Namespace) -> None:
    so_com_referencia = [
        nome
        for nome, valor in (
            ("--atraso-entre-canais-us", args.atraso_entre_canais_us),
            ("--diafonia", args.diafonia),
            ("--separadas", args.separadas),
            ("--perfil-referencia", args.perfil_referencia),
            ("--ganho-referencia", args.ganho_referencia),
            ("--resistencia", args.resistencia),
            ("--shunt", args.shunt),
            ("--ganho", args.ganho),
        )
        if valor is not None
    ]
    if args.espiras != 1:
        so_com_referencia.append("--espiras")
    if so_com_referencia:
        raise ErroUso(f"{', '.join(so_com_referencia)} só vale(m) com --canal-referencia (o modo de dois canais).")
    if args.ancora_ate is not None and args.ancora is None:
        raise ErroUso("--ancora-ate só vale com --ancora.")
    if args.saida_perfil is not None and args.perfil_base is None and args.ancora is None:
        raise ErroUso(
            "--saida-perfil precisa de --perfil-base (a calibração do ADC e o --ganho vêm dele), ou de --ancora."
        )


def _executar_um_canal(args: argparse.Namespace, f0: float, q: float) -> None:
    """O modo de um canal inteiro: mede, ajusta o modelo, relata, costura, ancora e grava."""
    entradas, rotulos, faixas, grandezas = [], [], set(), set()
    caminhos = list(args.arquivos)
    for caminho in caminhos:
        sinal, fs, dica, rotulo, faixa, grandeza = ler_quadrada(caminho, args)
        entradas.append((sinal, fs, dica, rotulo))
        rotulos.append(rotulo)
        faixas.add(faixa)
        grandezas.add(grandeza)
    if len(faixas) > 1:
        raise ErroUso(
            f"as capturas são de faixas diferentes do ADC ({', '.join(f'{f:g} V' for f in sorted(faixas))}): "
            "a resposta do ADS8688 pode depender da faixa; analise cada faixa separadamente."
        )
    if GRANDEZA_CORRENTE in grandezas:
        _avisar_da_corrente(args.entrada is not None)
    medidas, ajustes = _medir_e_ajustar(args, entradas, caminhos, f0, q)
    _relatar(caminhos, rotulos, medidas, ajustes)
    melhor = ajustes[0]
    f0, q, polo = melhor.f0_hz, melhor.q, melhor.polo_hz
    absolutos = costurar(medidas, f0, q, polo)
    combinada = combinar_em_grade(absolutos, f0, q, args.por_decada, polo)
    _relatar_coerencia(absolutos, combinada, f0, q, polo, args.por_decada, args.piso_sistematico)
    ancora = ajuste_ancora = None
    if args.ancora is not None:
        ancora = ler_perfil_complexo(args.ancora)
        ajuste_ancora = ajustar_a_ancora(combinada, ancora, args.ancora_ate)
        relatar_ancora(ancora.id, ajuste_ancora)
    if args.passa_alta:
        _conferir_passa_alta(medidas, melhor, ajuste_ancora)
    if args.csv is not None:
        _gravar_csv(args.csv, caminhos, medidas, f0, q, polo)
        _gravar_csv_grade(args.csv.with_name(args.csv.stem + "_grade.csv"), combinada)
    if args.plot is not None:
        gerar_grafico_bode(absolutos, combinada, rotulos, f0, q, args.plot, polo)
    if args.saida_perfil is not None:
        comum = (medidas, caminhos, melhor, args.id or args.saida_perfil.stem, next(iter(faixas)))
        if ancora is not None and ajuste_ancora is not None:
            perfil = _perfil_ancorado(combinada, ancora, ajuste_ancora, args.ancora_ate, *comum)
        else:  # sem a âncora, o --saida-perfil pede o --perfil-base
            perfil = _perfil_do_base(combinada, cast(Path, args.perfil_base), args.ganho_baixa_frequencia, *comum)
        gravar_perfil_validado(perfil, args.saida_perfil, len(perfil["pontos"]))


def _medir_e_ajustar(
    args: argparse.Namespace, entradas: list, caminhos: list[Path], f0: float, q: float
) -> tuple[list[RespostaQuadrada], list[AjusteFase]]:
    """As medidas de cada captura e os ajustes do modelo (com tudo, só a magnitude e só a fase). São duas ou três
    passadas: a 1ª com o modelo de partida, a 2ª com o ajustado (desenrolar a fase, prever o aliasing e o duty) e a 3ª
    com o polo, se ele entra."""
    referencias = None
    if args.entrada:
        limite = max(FRACAO_DA_NYQUIST * fs / 2 for _, fs, _, _ in entradas)
        referencias = medir_entradas(
            args.entrada, args, limite if args.freq_max is None else min(args.freq_max, limite)
        )
    medidas = _medir_todas(entradas, f0, q, math.inf, args)
    casadas = None
    if referencias is not None:
        casadas = casar_entradas(caminhos, medidas, referencias)
        medidas = [dividir_pela_entrada(r, e, f0, q, math.inf, c.name) for r, (c, e) in zip(medidas, casadas)]
    conjunto = ajustar_segunda_ordem(medidas, f0_inicial=f0, q_inicial=q)
    medidas = _medir_todas(entradas, conjunto.f0_hz, conjunto.q, math.inf, args, casadas)
    piso = _piso_das_variantes(medidas)
    if piso > args.piso_sistematico and not args.piso_fixo:
        log.info(
            f"As variantes de amplitude/offset mostram um piso de ~{piso:.3f} LSB por harmônico, acima do "
            f"--piso-sistematico ({args.piso_sistematico:g}): a análise usa {piso:.3f} (--piso-fixo mantém o dado)."
        )
        args.piso_sistematico = piso
        medidas = _medir_todas(entradas, conjunto.f0_hz, conjunto.q, math.inf, args, casadas)
    polo = math.inf
    if args.polo != "nao":
        sem = ajustar_segunda_ordem(medidas, f0_inicial=conjunto.f0_hz, q_inicial=conjunto.q)
        com = ajustar_segunda_ordem(medidas, f0_inicial=conjunto.f0_hz, q_inicial=conjunto.q, com_polo=True)
        if _escolher_polo(sem, com, args.polo):
            # com o polo, a previsão das razões do duty e do aliasing nos harmônicos altos muda
            conjunto, polo = com, com.polo_hz
            medidas = _medir_todas(entradas, conjunto.f0_hz, conjunto.q, polo, args, casadas)
    com_polo = math.isfinite(polo)
    partida = (conjunto.f0_hz, conjunto.q, com_polo, polo if com_polo else POLO_INICIAL_HZ)
    quais = ((True, True), (True, False), (False, True))  # a magnitude e a fase
    return medidas, [ajustar_segunda_ordem(medidas, mag, fase, *partida) for mag, fase in quais]


def _perfil_ancorado(
    combinada: RespostaCombinada,
    ancora: PerfilComplexo,
    ajuste: AjusteAncora,
    ate_hz: float | None,
    medidas: list[RespostaQuadrada],
    caminhos: list[Path],
    melhor: AjusteFase,
    ident: str,
    faixa: float | None,
) -> dict:
    """O perfil com os pontos da âncora até ``ate_hz`` e, acima, os da curva vezes K, com o atraso que ela fixou."""
    ate = ate_hz if ate_hz is not None else float(ancora.freq_hz[-1])
    ancorada = curva_ancorada(combinada, ajuste)
    perfil = montar_perfil_com_fase(ancora.dados, ancorada, medidas, caminhos, melhor, 1.0, ident, faixa)
    perfil["pontos"] = pontos_combinados(ancorada, ancora, ate)
    perfil["faixa_freq_valida_hz"] = [perfil["pontos"][0]["freq_hz"], perfil["pontos"][-1]["freq_hz"]]
    perfil["calibracao_adc"]["n_pontos"] = len(perfil["pontos"])
    perfil["calibracao_adc"]["modo_referencia"] = (
        f"ondas quadradas num canal, ancoradas no perfil '{ancora.id}' (K e o atraso) até {ate / 1e3:.1f} kHz"
    )
    fase = perfil["resposta_fase"]
    fase["k_baixa_frequencia"] = round(math.exp(ajuste.ln_k), 6)
    fase["ganho"] = f"o da âncora '{ancora.id}' até {ate / 1e3:.1f} kHz; acima, o da curva vezes K"
    fase["fase"] = (
        f"a da âncora '{ancora.id}' até {ate / 1e3:.1f} kHz; acima, a da curva com o atraso que a âncora fixou"
    )
    fase["ancora"] = resumo_da_ancora(ancora.id, ate, ajuste)
    return perfil


def _perfil_do_base(
    combinada: RespostaCombinada,
    perfil_base: Path,
    k: float | None,
    medidas: list[RespostaQuadrada],
    caminhos: list[Path],
    melhor: AjusteFase,
    ident: str,
    faixa: float | None,
) -> dict:
    """O perfil com a calibração do ``perfil_base`` e o ganho em baixa frequência ``k`` (``None``: a mediana dos pontos
    dele abaixo de 1 kHz)."""
    base = json.loads(perfil_base.read_text(encoding="utf-8"))
    carregar_perfil_sonda(perfil_base)  # valida o base
    if k is None:
        baixos = [p["ganho"] for p in base.get("pontos", []) if p["freq_hz"] < 1000]
        if not baixos:
            raise ErroUso("o perfil base não tem pontos abaixo de 1 kHz: passe --ganho-baixa-frequencia.")
        k = float(np.median(baixos))
        log.info(
            f"K (ganho em baixa frequência) = {k:.5f}: a mediana de {len(baixos)} ponto(s) do perfil base abaixo de 1 kHz."
        )
    return montar_perfil_com_fase(base, combinada, medidas, caminhos, melhor, k, ident, faixa)
