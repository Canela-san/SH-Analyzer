"""A incerteza dos números que a interface mostra (CIE-02): de onde veio o traço (o conversor, a faixa, a sonda e as etapas
da cadeia dele) vira a ``CadeiaDeMedida`` do motor (``supraharmonicos.incerteza``), e cada medida, o orçamento dela.

Nem todo traço tem um: os dados importados não dizem o conversor, uma captura sem o cabeçalho não diz a faixa, e uma etapa
que muda a grandeza (a derivada, a integral, uma expressão) muda a conta inteira. Aí vale o motivo, e o número fica sem ±.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
import supraharmonicos.api as api
from supraharmonicos.api import MedidasDaRegiao
from supraharmonicos.api import incerteza as motor

from .cadeia import Cadeia, ContextoDaCadeia, CorrecaoSonda, Filtro, RemoverDC

# Os motivos de um número não ter o ±: a interface os traduz (areas/analise/medidas.py).
DADOS_DE_FORA = "os dados são importados, e o conversor deles não é conhecido"
SEM_A_FAIXA = "a captura não registra a faixa do conversor"
OUTRA_GRANDEZA = "uma etapa da cadeia do traço muda a grandeza medida"
NIVEL_DE_DENSIDADE = "no modo ruído, cada nível é uma densidade, com o intervalo de confiança do Welch"


@dataclass(frozen=True)
class Incertezas:
    """Os orçamentos das medidas de um traço (por nome: ``media``, ``rms``, ``pico``, ``pico_a_pico``, ``f1`` e ``delta_y``), ou
    o ``motivo`` de não haver."""

    orcamentos: Mapping[str, motor.Orcamento] = field(default_factory=dict)
    motivo: str = ""
    relogio: float | None = None  # o erro do relógio da placa (o limite, em fração)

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
    if any(not isinstance(e, (Filtro, CorrecaoSonda, RemoverDC)) for e in cadeia.ligadas):
        return None, OUTRA_GRANDEZA
    sem_dc = any(
        isinstance(e, RemoverDC) or (isinstance(e, Filtro) and e.filtro in ("passa_altas", "passa_faixa"))
        for e in cadeia.ligadas
    )
    correcao = next((e for e in cadeia.ligadas if isinstance(e, CorrecaoSonda)), None)
    perfil = correcao.perfil_usado(contexto) if correcao is not None and contexto is not None else None
    medida = motor.do_canal(canal, perfil=perfil, ganho=ganho, somado=offset, sem_dc=sem_dc)
    return (medida, "") if medida is not None else (None, SEM_A_FAIXA)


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


def das_bandas(medida: motor.CadeiaDeMedida, bandas) -> tuple[motor.Orcamento, ...]:
    """O orçamento do RMS de cada banda da IEC 61000-4-7 (a média da potência das janelas, retangulares)."""
    janelas = max(int(np.sum(np.isfinite(bandas.niveis).any(axis=1))), 1)
    meia = bandas.largura_hz / 2
    independentes = bandas.largura_hz * bandas.duracao_janela_s
    return tuple(
        medida.da_banda(float(nivel), c - meia, c + meia, bins_independentes=independentes, n_medias=janelas)
        for c, nivel in zip(bandas.centros_hz.tolist(), bandas.estatisticas()["rms"], strict=True)
    )
