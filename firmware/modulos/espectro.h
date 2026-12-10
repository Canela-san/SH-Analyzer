/*
 * As contas do 'ler_adc verificar': o espectro de um bloco, as bandas acima do piso e o que é sinal ou imagem (aliasing).
 */
#ifndef LER_ADC_ESPECTRO_H
#define LER_ADC_ESPECTRO_H

#include <stddef.h>
#include <stdint.h>

#define VERIFICAR_LARGURA_BANDA_HZ 200.0
#define VERIFICAR_DESCARTE 8192u                  // amostras do começo: o passa-alta e o ADC acomodando (20 ms a 400 kS/s)
#define VERIFICAR_MAX_COMPONENTES 48
#define VERIFICAR_MAIS_ALTAS 5                    // as bandas mais altas de cada taxa, no -v
#define VERIFICAR_FOLGA_HZ 400.0                  // a mesma componente em duas taxas: as bandas se tocam com esta folga

enum situacao_componente { COMPONENTE_FORA = 0, COMPONENTE_CONFIRMADA, COMPONENTE_IMAGEM, COMPONENTE_SO_NESTA_TAXA };

struct componente_espectral {
    double f_inicio, f_fim;             // as bordas das bandas acima do limiar (Hz)
    double f_pico;                      // o bin mais forte entre elas
    double excesso_db;                  // a banda mais forte, acima do piso local
    double rms_lsb;                     // as bandas somadas, em LSB rms no pino
    int situacao;                       // enum situacao_componente
    double f_verdadeira;                // [imagem] a frequência que explica a componente em todas as taxas
};

struct analise_espectral {
    uint32_t taxa;
    double fs, nyquist;
    int segmentos;
    int num_bandas;
    double piso_mediano_lsb;            // a mediana do piso local, em LSB rms por banda
    int num_componentes;
    int componentes_demais;             // as que passaram do limiar mas não couberam
    struct componente_espectral componentes[VERIFICAR_MAX_COMPONENTES];
    double mais_altas_hz[VERIFICAR_MAIS_ALTAS], mais_altas_db[VERIFICAR_MAIS_ALTAS];   // o centro e o excesso
};

void analisar_bloco(const uint16_t *amostras, size_t n, double fs, double de, double limiar_db,
                    struct analise_espectral *a);
double dobrar_na_nyquist(double f, double fs);
int classificar_componentes(struct analise_espectral *a, int num, double de, double ate);
double ganho_do_filtro_do_adc(double f);

#endif
