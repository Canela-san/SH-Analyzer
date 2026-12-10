/*
 * O sinal de cada canal, acumulado sobre todas as amostras da captura.
 */
#ifndef LER_ADC_ESTATISTICA_H
#define LER_ADC_ESTATISTICA_H

#include <stddef.h>
#include <stdint.h>

// [v9] O sinal de cada canal, acumulado em TODAS as amostras gravadas: mínimo, máximo, saturadas, média e desvio padrão.
// Vai para o cabeçalho e para o resumo: a saturação ou um nível absurdo aparecem no fim de toda captura, e não só na
// análise. A soma é exata (inteira, em torno do meio da escala); a dos quadrados, em double.
struct estatistica_canal {
    uint16_t minimo, maximo;
    uint64_t saturadas, n;
    int64_t soma;                           // de (código - 32768)
    double soma2;
};

void acumular_estatisticas(const uint16_t *amostras, size_t n, int num_canais, unsigned long long ja_gravadas,
                           struct estatistica_canal *e);
double media_dos_codigos(const struct estatistica_canal *e);
double desvio_dos_codigos(const struct estatistica_canal *e);

#endif
