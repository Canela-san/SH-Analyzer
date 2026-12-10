#include "cabecalho.h"

#include <stddef.h>
#include <stdint.h>

const double FAIXA_ADC_ESPAN_V[] = {20.48, 10.24, 5.12};

// CRC-32 refletido, polinômio 0xEDB88320 (o do zlib): o Python confere com zlib.crc32. Incremental, como o do zlib:
// comece com 0 e passe o valor devolvido à chamada seguinte. Por tabela (1 KiB, montada no 1º uso): desde a v9 o CRC
// das amostras passa por 2 MB a cada bloco, e bit a bit isso custaria ~0,2 s por bloco no Cortex-A8.
uint32_t atualizar_crc32(uint32_t crc, const void *dados, size_t tamanho) {
    static uint32_t tabela[256];
    static int tabela_pronta = 0;
    if (!tabela_pronta) {
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t c = i;
            for (int bit = 0; bit < 8; bit++) {
                c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
            }
            tabela[i] = c;
        }
        tabela_pronta = 1;
    }
    const uint8_t *bytes = (const uint8_t *)dados;
    crc = ~crc;
    for (size_t i = 0; i < tamanho; i++) {
        crc = tabela[(crc ^ bytes[i]) & 0xFFu] ^ (crc >> 8);
    }
    return ~crc;
}

uint32_t calcular_crc32(const void *dados, size_t tamanho) {
    return atualizar_crc32(0u, dados, tamanho);
}
