"""O perfil do ADC da placa (docs/gui-plano-v1.1.md, D.1; ``sh_placa/perfil_do_adc.py``): as regras do ADS8688 num
lugar só, o pedido e a Captura lendo dele, e os AD7606C como os próximos (fora do firmware até a placa nova)."""

import pytest
from sh_placa import pedido
from sh_placa.perfil_do_adc import AD7606C_16, AD7606C_18, ADS8688, PERFIL_DA_PLACA, perfil
from supraharmonicos import constantes as const


def test_o_ads8688_e_o_da_placa_e_o_pedido_le_dele():
    assert PERFIL_DA_PLACA is ADS8688 and ADS8688.no_firmware
    assert pedido.FAIXAS_V == ADS8688.faixas_v == tuple(const.FAIXAS_ADC_TOTAL_V[k]
                                                        for k in sorted(const.FAIXAS_ADC_TOTAL_V))
    assert pedido.FREQUENCIA_MAXIMA_HZ == 500_000 and pedido.NUM_CANAIS == 8
    assert pedido.Canal(1).lsb_v == pytest.approx(20.48 / 65536)
    assert ADS8688.taxa_maxima_hz(4) == 500_000                       # multiplexado: o total se divide


def test_os_ad7606c_sao_simultaneos_e_ficam_fora_do_firmware():
    for p, bits in ((AD7606C_16, 16), (AD7606C_18, 18)):
        assert p.bits == bits and p.simultaneo and not p.no_firmware
        assert p.taxa_maxima_hz(8) == 8_000_000 and 20.0 in p.faixas_v     # ±10 V: 20 V de pico a pico
    assert AD7606C_18.lsb_v(20.0) == pytest.approx(20.0 / 2 ** 18)
    assert perfil("ad7606c-18") is AD7606C_18
    with pytest.raises(ValueError):
        perfil("ads1256")
    assert "500 kS/s no total" in ADS8688.descricao and "por canal" in AD7606C_16.descricao
