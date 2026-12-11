"""O perfil do ADC da placa (docs/gui-plano-v1.1.md, D.1): as regras de um conversor num lugar só, para o pedido de
captura (``pedido.py``), o formulário da Captura e o contrato com o ``ler_adc.c`` lerem daqui, e não de números
espalhados.

* :data:`ADS8688` é o da placa de hoje (o único que o firmware lê): 16 bits, 8 canais multiplexados, as faixas
  bipolares ±10,24, ±5,12 e ±2,56 V (na ordem dos códigos ``FAIXA_ADC_*`` do C), 500 kS/s no total, e o único
  anti-aliasing da cadeia, o passa-baixa de 2ª ordem dele (~15 kHz).
* :data:`AD7606C_16` e :data:`AD7606C_18` são os próximos (os datasheets em ``docs/datasheets/``): 8 canais
  **simultâneos**, 1 MS/s em cada, as faixas bipolares de ±2,5 a ±12,5 V e o filtro de 25 ou 220 kHz por canal.
  Ficam marcados como fora do firmware (``no_firmware``) até a placa nova existir: a Captura não os oferece.

As faixas são as **totais** (de pico a pico: ±10,24 V é 20,48 V), como o cabeçalho e o ``--faixa-adc`` as dizem.
"""

from __future__ import annotations

from dataclasses import dataclass

from supraharmonicos.constantes import FAIXAS_ADC_TOTAL_V


@dataclass(frozen=True)
class PerfilDoADC:
    id: str
    nome: str
    bits: int
    canais: int
    faixas_v: tuple[float, ...]  # as totais, na ordem dos códigos do firmware
    faixa_padrao_v: float
    taxa_maxima_total_hz: int  # o conversor inteiro (multiplexado: dividida entre os canais)
    taxa_maxima_por_canal_hz: int
    simultaneo: bool  # todos os canais no mesmo instante (sem o atraso entre eles)
    filtro_hz: tuple[float, ...]  # o anti-aliasing interno (as opções, quando há mais de uma)
    no_firmware: bool  # o ler_adc.c sabe ler este conversor

    def lsb_v(self, faixa_v: float) -> float:
        """O passo de um código na faixa total ``faixa_v``."""
        return faixa_v / (1 << self.bits)

    def taxa_maxima_hz(self, n_canais: int) -> int:
        """A taxa total que ``n_canais`` ligados alcançam (a soma das taxas dos canais)."""
        n = max(1, int(n_canais))
        return self.taxa_maxima_total_hz if not self.simultaneo else self.taxa_maxima_por_canal_hz * n

    @property
    def descricao(self) -> str:
        modo = "simultâneos" if self.simultaneo else "multiplexados"
        taxa = (
            f"{self.taxa_maxima_por_canal_hz // 1000} kS/s por canal"
            if self.simultaneo
            else f"{self.taxa_maxima_total_hz // 1000} kS/s no total"
        )
        return f"{self.nome}: {self.bits} bits, {self.canais} canais {modo}, {taxa}"


ADS8688 = PerfilDoADC(
    "ads8688",
    "ADS8688",
    16,
    8,
    tuple(FAIXAS_ADC_TOTAL_V[k] for k in sorted(FAIXAS_ADC_TOTAL_V)),
    20.48,
    500_000,
    500_000,
    False,
    (15_000.0,),
    True,
)

AD7606C_16 = PerfilDoADC(
    "ad7606c-16",
    "AD7606C-16",
    16,
    8,
    (25.0, 20.0, 12.5, 10.0, 5.0),
    20.0,
    8_000_000,
    1_000_000,
    True,
    (25_000.0, 220_000.0),
    False,
)

AD7606C_18 = PerfilDoADC(
    "ad7606c-18",
    "AD7606C-18",
    18,
    8,
    (25.0, 20.0, 12.5, 10.0, 5.0),
    20.0,
    8_000_000,
    1_000_000,
    True,
    (25_000.0, 220_000.0),
    False,
)

PERFIS = {p.id: p for p in (ADS8688, AD7606C_16, AD7606C_18)}
PERFIL_DA_PLACA = ADS8688
"""O conversor da placa de hoje: o que o pedido, a Captura e o ``ler_adc.c`` usam."""


def perfil(id: str) -> PerfilDoADC:
    try:
        return PERFIS[id]
    except KeyError:
        raise ValueError(f"ADC desconhecido: {id!r} (use {', '.join(PERFIS)})") from None


__all__ = ["AD7606C_16", "AD7606C_18", "ADS8688", "PERFIL_DA_PLACA", "PERFIS", "PerfilDoADC", "perfil"]
