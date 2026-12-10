"""O código do ``ler_adc`` num texto só, para os testes que conferem o que está escrito nele: os cabeçalhos dos módulos,
os ``firmware/modulos/*.c`` e o ``firmware/ler_adc.c``. O ``memoria_pru.h`` fica de fora: é o contrato com a PRU, e os
testes que o conferem o leem à parte."""

from pathlib import Path

FIRMWARE = Path(__file__).resolve().parents[2] / "firmware"


def texto_do_ler_adc(firmware: Path = FIRMWARE) -> str:
    modulos = firmware / "modulos"
    arquivos = [*sorted(modulos.glob("*.h")), *sorted(modulos.glob("*.c")), firmware / "ler_adc.c"]
    return "\n".join(a.read_text(encoding="utf-8") for a in arquivos)
