/* O CRC-32 (o do zlib) do cabeçalho e das amostras (firmware/modulos/cabecalho.c). */
#include "modulos/cabecalho.h"

#include <stdint.h>

#include "conferir.h"

int main(void) {
    CONFERIR(calcular_crc32("", 0) == 0);
    CONFERIR(calcular_crc32("123456789", 9) == 0xCBF43926u);                        // o vetor de conferência do CRC-32
    uint32_t crc = 0;
    for (const char *p = "123456789"; *p != '\0'; p++) {
        crc = atualizar_crc32(crc, p, 1);                                           // aos pedaços dá o mesmo
    }
    CONFERIR(crc == 0xCBF43926u);
    return resultado_dos_testes();
}
