/*
 * A linha de comando: cada texto vira um número conferido ou uma mensagem de erro, e o conjunto, a struct
 * configuracao. Nada aqui toca a placa nem o disco.
 */
#ifndef LER_ADC_PARSING_H
#define LER_ADC_PARSING_H

#include <stdint.h>
#include <time.h>

#include "../memoria_pru.h"
#include "cabecalho.h"

// Tudo o que a captura precisa, já validado: nada aqui toca a placa nem o disco.
struct configuracao {
    uint32_t frequencia;
    uint32_t ticks;
    int canais[ADS8688_MAX_CANAIS];                       // em ordem crescente
    int num_canais;
    uint32_t mascara;                                     // AUTO_SEQ_EN
    uint8_t grandezas[ADS8688_MAX_CANAIS];                // por posição de canais[]
    char sondas[ADS8688_MAX_CANAIS][CABECALHO_SONDA_ID_TAMANHO];
    uint8_t faixas[ADS8688_MAX_CANAIS];
    double ganhos[ADS8688_MAX_CANAIS];                    // [v9] --ganho por posição de canais[]; 0 = não declarado
    uint32_t range_sel;                                   // 4 bits por canal, indexado pelo NÚMERO do canal
    uint32_t atrasos_cs[3];
    uint32_t modo_spi;
    unsigned long long blocos;                            // 0 = até Ctrl+C
    double duracao_pedida;                                // 0 sem --duracao
    uint32_t amostras_por_bloco;                          // [05/12/2026] o tamanho de cada bloco (o buffer da PRU)
    int bloco_automatico;                                 // o amostras_por_bloco veio da conta automática
    const char *titulo;
    const char *descricao;
    const char *arquivo;
    int continua;                                         // -o -: a captura no stdout
    char arquivo_automatico[64];
    time_t instante;
    uint32_t instante_ns;
    int forcar_taxa;
    int sem_fila;                                         // --sem-fila: com a PRU ocupada, sai na hora (SAIDA_OCUPADA)
    double espera_maxima_s;                               // --esperar-no-maximo: o limite da fila (< 0: sem limite)
};

void imprimir_ajuda(const char *argv0);
const char *nome_da_grandeza(uint8_t grandeza);
char fase_do_modo_spi(uint32_t modo);
int analisar_frequencia(const char *texto, uint32_t *frequencia);
int analisar_lista_canais(const char *texto, int *canais);
int analisar_lista_grandezas(const char *texto, const int *canais, int num_canais, uint8_t *grandezas);
int analisar_lista_sondas(const char *texto, const int *canais, int num_canais,
                          char sondas[][CABECALHO_SONDA_ID_TAMANHO]);
int analisar_lista_faixas(const char *texto, const int *canais, int num_canais, uint8_t *faixas);
int analisar_lista_ganhos(const char *texto, const int *canais, int num_canais, double *ganhos);
int analisar_modo_spi(const char *texto);
int analisar_atrasos_cs(const char *texto, uint32_t atrasos[3]);
double analisar_duracao_em_segundos(const char *texto);
unsigned long long calcular_blocos_para_duracao(double segundos, uint32_t frequencia,
                                                uint32_t amostras_por_bloco);
uint32_t ajustar_aos_canais(unsigned long long amostras, int num_canais);
uint32_t amostras_por_bloco_automatico(uint32_t frequencia, int num_canais, double duracao);
uint32_t teto_ticks_da_pru(uint32_t modo_spi, const uint32_t atrasos[3]);
int conferir_teto_da_taxa(uint32_t frequencia, uint32_t modo_spi, const uint32_t atrasos[3], int forcar);
const char *valor_da_opcao(int argc, char *argv[], int *i);
int analisar_argumentos(int argc, char *argv[], struct configuracao *c);

#endif
