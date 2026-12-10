/*
 * O sistema, a placa e o disco, para o cabeçalho de cada captura.
 */
#ifndef LER_ADC_SISTEMA_H
#define LER_ADC_SISTEMA_H

#include <stdint.h>
#include <sys/statvfs.h>

#include "cabecalho.h"

struct sistema {
    char sistema_operacional[CABECALHO_SISTEMA_TAMANHO];
    char kernel[CABECALHO_KERNEL_TAMANHO];
    char hostname[CABECALHO_HOSTNAME_TAMANHO];            // [v9]
    char placa[CABECALHO_PLACA_TAMANHO];
    uint32_t relogio_sincronizado;
    uint32_t uptime_s;
    uint32_t carga_1min_milesimos;
    uint32_t memoria_disponivel_kib;
    uint32_t disco_programa_total_kib;
    uint32_t disco_programa_livre_kib;
};

uint32_t relogio_sincronizado(void);
uint32_t memoria_disponivel_kib(const char *meminfo);
void espaco_em_disco(int ok, const struct statvfs *s, uint32_t *total_kib, uint32_t *livre_kib);
void ler_sistema(struct sistema *s);

#endif
