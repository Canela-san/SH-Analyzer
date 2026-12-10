/*
 * Os sinais que param a captura e o relógio que a mede.
 */
#ifndef LER_ADC_EXECUCAO_H
#define LER_ADC_EXECUCAO_H

#include <signal.h>

extern volatile sig_atomic_t manter_execucao;    // 0: parar no fim do bloco (um sinal, ou a gravação que falhou)
extern volatile sig_atomic_t sinal_recebido;     // o sinal que parou a captura, ou 0

void instalar_sinais(void);
double segundos_monotonicos(void);

#endif
