/* As contas do verificar (firmware/modulos/espectro.c): um tom conhecido, achado na frequência e no nível dele, e o mesmo
 * tom acima da Nyquist, reconhecido como imagem pelas duas taxas. */
#include "modulos/espectro.h"

#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "conferir.h"

#define AMOSTRAS (1u << 18)
#define LIMIAR_DB 15.0

static uint16_t amostras[AMOSTRAS];

// Um tom de 'amplitude' LSB em f, com o ruído do ADC (±1 LSB, sempre a mesma sequência).
static void sintetizar(double f, double amplitude, double fs) {
    uint32_t estado = 2463534242u;
    for (unsigned i = 0; i < AMOSTRAS; i++) {
        estado ^= estado << 13;
        estado ^= estado >> 17;
        estado ^= estado << 5;
        double ruido = (double)(estado % 2001u) / 1000.0 - 1.0;
        amostras[i] = (uint16_t)lround(32768.0 + amplitude * sin(2.0 * M_PI * f * i / fs) + ruido);
    }
}

static void analisar(struct analise_espectral *a, uint32_t taxa, double f, double amplitude) {
    memset(a, 0, sizeof(*a));
    a->taxa = taxa;
    sintetizar(f, amplitude, taxa);
    analisar_bloco(amostras, AMOSTRAS, taxa, 2000.0, LIMIAR_DB, a);
}

int main(void) {
    struct analise_espectral *a = calloc(2, sizeof(*a));
    if (a == NULL) {
        return 1;
    }
    analisar(&a[0], 400000, 30000.0, 100.0);
    analisar(&a[1], 312500, 30000.0, 100.0);
    CONFERIR(a[0].num_componentes == 1 && a[1].num_componentes == 1);
    CONFERIR_PERTO(a[0].componentes[0].f_pico, 30000.0, 100.0);
    CONFERIR_PERTO(a[0].componentes[0].rms_lsb, 100.0 / sqrt(2.0), 2.0);
    CONFERIR(classificar_componentes(a, 2, 2000.0, 150000.0) == 1);
    CONFERIR(a[0].componentes[0].situacao == COMPONENTE_CONFIRMADA);

    analisar(&a[0], 400000, 270000.0, 100.0);                       // 270 kHz: 130 kHz numa taxa, 42,5 kHz na outra
    analisar(&a[1], 312500, 270000.0, 100.0);
    CONFERIR_PERTO(a[0].componentes[0].f_pico, dobrar_na_nyquist(270000.0, 400000.0), 100.0);
    CONFERIR_PERTO(a[1].componentes[0].f_pico, dobrar_na_nyquist(270000.0, 312500.0), 100.0);
    CONFERIR(classificar_componentes(a, 2, 2000.0, 150000.0) == 0);
    CONFERIR(a[0].componentes[0].situacao == COMPONENTE_IMAGEM);
    CONFERIR_PERTO(a[0].componentes[0].f_verdadeira, 270000.0, 400.0);

    analisar(&a[0], 400000, 30000.0, 0.0);                          // só o ruído: nada a acusar
    CONFERIR(a[0].num_componentes == 0);

    CONFERIR_PERTO(dobrar_na_nyquist(130000.0, 400000.0), 130000.0, 1e-9);
    CONFERIR_PERTO(dobrar_na_nyquist(270000.0, 400000.0), 130000.0, 1e-9);
    CONFERIR_PERTO(dobrar_na_nyquist(430000.0, 400000.0), 30000.0, 1e-9);
    CONFERIR(ganho_do_filtro_do_adc(100.0) > 0.99 && ganho_do_filtro_do_adc(100000.0) < 0.1);
    free(a);
    return resultado_dos_testes();
}
