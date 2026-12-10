/*
 * A captura: solta a PRU, leva cada bloco pronto da DDR para a fila de gravação e fecha o arquivo.
 */
#ifndef LER_ADC_CAPTURA_H
#define LER_ADC_CAPTURA_H

#include "parsing.h"

// Uma captura do começo ao fim. argc e argv vão para o cabeçalho (a linha de comando, como digitada). Devolve o código
// de saída do programa (SAIDA_*).
int executar_captura(const struct configuracao *config, int argc, char *argv[]);

#endif
