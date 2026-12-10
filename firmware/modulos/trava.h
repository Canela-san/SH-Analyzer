/*
 * Uma captura por vez: a trava que todo ler_adc pega antes de tocar na PRU.
 */
#ifndef LER_ADC_TRAVA_H
#define LER_ADC_TRAVA_H

int pegar_a_trava(int sem_fila, double espera_maxima_s, const char *o_que, int *codigo);

#endif
