"""A incerteza dos números que a interface mostra (CIE-02): de onde veio o traço (o conversor, a faixa, a sonda e as etapas
da cadeia dele) vira a ``CadeiaDeMedida`` do motor (``supraharmonicos.incerteza``), e cada medida, o orçamento dela.

Nem todo traço tem um: os dados importados não dizem o conversor, uma captura sem o cabeçalho não diz a faixa, e uma etapa
que muda a grandeza (a derivada, a integral, uma expressão) muda a conta inteira. Aí vale o motivo, e o número fica sem ±.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
import supraharmonicos.api as api
from supraharmonicos.api import MedidasDaRegiao
from supraharmonicos.api import incerteza as motor

from .cadeia import Cadeia, ContextoDaCadeia, CorrecaoSonda, Filtro, RemoverDC
from .qualidade import medias_equivalentes

# Os motivos de um número não ter o ±: a interface os traduz (areas/analise/medidas.py).
DADOS_DE_FORA = "os dados são importados, e o conversor deles não é conhecido"
SEM_A_FAIXA = "a captura não registra a faixa do conversor"
OUTRA_GRANDEZA = "uma etapa da cadeia do traço muda a grandeza medida"
NIVEL_DE_DENSIDADE = "no modo ruído, cada nível é uma densidade, com o intervalo de confiança do Welch"


BINS_DO_PISO = (6, 60)
"""O piso em volta de um tom: a mediana dos bins a estas distâncias dele, dos dois lados."""


@dataclass(frozen=True)
class Incertezas:
    """Os orçamentos das medidas de um traço (por nome: ``media``, ``rms``, ``pico``, ``pico_a_pico``, ``f1`` e ``delta_y``), ou
    o ``motivo`` de não haver."""

    orcamentos: Mapping[str, motor.Orcamento] = field(default_factory=dict)
    motivo: str = ""

    @property
    def so_o_conversor(self) -> bool:
        return any(o.faltando for o in self.orcamentos.values())


def cadeia_de_medida(
    captura: api.Captura,
    numero: int,
    cadeia: Cadeia,
    contexto: ContextoDaCadeia | None,
    ganho: float = 1.0,
    offset: float = 0.0,
) -> tuple[motor.CadeiaDeMedida | None, str]:
    """A cadeia de medida do canal ``numero`` com as etapas e o ganho do traço, ou ``(None, motivo)``."""
    canal = captura.canal(numero)
    if captura.hdf5 is not None and captura.hdf5.importado_de is not None:
        return None, DADOS_DE_FORA
    if not canal.faixa_confiavel or not canal.ganho:
        return None, SEM_A_FAIXA
    if any(not isinstance(e, (Filtro, CorrecaoSonda, RemoverDC)) for e in cadeia.ligadas):
        return None, OUTRA_GRANDEZA
    sem_dc = any(
        isinstance(e, RemoverDC) or (isinstance(e, Filtro) and e.filtro in ("passa_altas", "passa_faixa"))
        for e in cadeia.ligadas
    )
    da_sonda = _incerteza_da_sonda(canal, cadeia, contexto, ganho)
    return motor.CadeiaDeMedida(
        motor.ADS8688,
        faixa_v=canal.escala / canal.ganho * 2**16,
        escala=canal.ganho * ganho,
        taxa_hz=canal.taxa_hz,
        incerteza_do_sensor=da_sonda,
        somado=offset,
        sem_dc=sem_dc,
    ), ""


def _incerteza_da_sonda(canal: api.CanalDaCaptura, cadeia: Cadeia, contexto, ganho: float):
    """A do perfil que a cadeia aplica; nenhuma, quando o valor é a tensão no pino do conversor; None (não se sabe) no
    resto: um ganho declarado ou digitado é o de um sensor, e ninguém disse o quanto ele erra."""
    correcao = next((e for e in cadeia.ligadas if isinstance(e, CorrecaoSonda)), None)
    if correcao is not None and contexto is not None:
        perfil = correcao.perfil_usado(contexto)
        if perfil is not None:
            return perfil.incerteza_em if perfil.incerteza_estimada is not None else None
    if not canal.ganho_declarado and ganho == 1.0 and canal.perfil is None:
        return motor.sem_sensor
    return None


def das_medidas(medida: motor.CadeiaDeMedida, m: MedidasDaRegiao, delta_y: float | None = None) -> Incertezas:
    """Os orçamentos das medidas de uma região."""
    orcamentos = {
        "media": medida.da_media(m.media, m.n_amostras),
        "rms": medida.do_rms(m.rms, m.media, m.n_amostras),
        "pico": medida.do_pico(m.pico),
        "pico_a_pico": medida.do_pico_a_pico(m.pico_a_pico),
    }
    if m.f1_hz:
        orcamentos["f1"] = medida.da_fundamental(m.f1_hz, m.rms_ac, m.duracao_s)
    if delta_y is not None:
        orcamentos["delta_y"] = medida.do_pico_a_pico(delta_y)
    return Incertezas(orcamentos)


class NiveisDoEspectro:
    """Os orçamentos dos níveis de um espectro no modo tom: o maior componente é procurado uma vez, e cada cursor só lê os
    bins em volta dele."""

    def __init__(self, medida: motor.CadeiaDeMedida, espectro: api.Espectro):
        self.medida, self.espectro = medida, espectro
        k = 1 + int(np.argmax(espectro.db[1:])) if len(espectro.db) > 1 else 0
        self.maior = (float(espectro.freqs_hz[k]), _rms_do_bin(espectro, k))
        self.medias = medias_equivalentes(espectro.n_segmentos) if espectro.n_segmentos > 1 else 1.0

    def piso_em(self, k: int) -> float:
        """O RMS do ruído por bin em volta do bin ``k`` (a mediana da potência, levada à média dela)."""
        perto, longe = BINS_DO_PISO
        db = self.espectro.db
        vizinhos = np.concatenate((db[max(1, k - longe) : max(1, k - perto)], db[k + perto : k + longe]))
        if not len(vizinhos):
            return 0.0
        media_da_potencia = (1 - 2 / (9 * 2 * self.medias)) ** -3  # a mediana do χ², por Wilson e Hilferty
        return 10 ** (float(np.median(vizinhos)) / 20) / math.sqrt(2) * math.sqrt(media_da_potencia)

    def no_bin(self, f_hz: float) -> motor.Orcamento:
        """O orçamento do nível (RMS) lido no bin mais perto de ``f_hz``."""
        e = self.espectro
        k = int(min(max(round((f_hz - e.freqs_hz[0]) / e.resolucao_hz), 0), len(e.db) - 1))
        f = float(e.freqs_hz[k])
        ao_lado = max(float(e.db[j]) for j in (max(k - 1, 1), min(k + 1, len(e.db) - 1)) if j != k)
        return self.medida.do_tom(
            _rms_do_bin(e, k),
            f,
            resolucao_hz=e.resolucao_hz,
            janela=e.janela,
            kaiser_beta=e.parametros.kaiser_beta if e.janela == "kaiser" else 0.0,
            vizinho=10 ** ((ao_lado - float(e.db[k])) / 20),
            piso=self.piso_em(k),
            n_medias=self.medias,
            maior=self.maior,
        )


def _rms_do_bin(espectro: api.Espectro, k: int) -> float:
    return 10 ** (float(espectro.db[k]) / 20) / math.sqrt(2)


def das_bandas(medida: motor.CadeiaDeMedida, bandas) -> tuple[motor.Orcamento, ...]:
    """O orçamento do RMS de cada banda da IEC 61000-4-7 (a média da potência das janelas, retangulares)."""
    janelas = max(int(np.sum(np.isfinite(bandas.niveis).any(axis=1))), 1)
    meia = bandas.largura_hz / 2
    independentes = bandas.largura_hz * bandas.duracao_janela_s
    return tuple(
        medida.da_banda(float(nivel), c - meia, c + meia, bins_independentes=independentes, n_medias=janelas)
        for c, nivel in zip(bandas.centros_hz.tolist(), bandas.estatisticas()["rms"], strict=True)
    )
