/*
 * O que a captura diz a uma pessoa: a configuração no começo e o resultado no fim.
 */
#ifndef LER_ADC_RELATORIO_H
#define LER_ADC_RELATORIO_H

#include <stdint.h>

#include "../memoria_pru.h"
#include "estatistica.h"
#include "parsing.h"
#include "pru.h"
#include "sistema.h"

// O que a captura deixou: um resultado e os números, sempre no mesmo formato (o varrer_taxa.sh lê as linhas
// Integridade, Grade, SPI e Taxa medida).
struct resultado {
    unsigned long long blocos;
    unsigned long long amostras;
    double taxa_medida;                     // 0 = não medida (menos de 2 blocos)
    double pior_gravacao_s;
    double soma_gravacao_s;                 // para a média por bloco
    unsigned fila_maior, fila_capacidade;   // a fila de gravação: quantos blocos esperaram juntos, de quantos
    int erro_escrita;
    int saida_fechada;                      // -o -: quem recebia parou (EPIPE)
    int adc_mudo;
    int interrompida;                       // um sinal parou a captura antes dos blocos pedidos
    struct estatistica_canal canais[ADS8688_MAX_CANAIS];    // [v9] o sinal de cada canal (por posição)
};

double gib(uint32_t kib);
void imprimir_configuracao(const struct configuracao *c, const struct sistema *s, double segundos_por_bloco);
void imprimir_resultado(const struct configuracao *c, volatile struct shared_control *ctrl,
                        const struct contadores_integridade *n, const struct resultado *r);

#endif
