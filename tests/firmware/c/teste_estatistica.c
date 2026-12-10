/* O sinal de cada canal, acumulado por bloco (firmware/modulos/estatistica.c). */
#include "modulos/estatistica.h"

#include <math.h>
#include <stdint.h>
#include <string.h>

#include "conferir.h"
#include "memoria_pru.h"

int main(void) {
    struct estatistica_canal e[ADS8688_MAX_CANAIS];
    memset(e, 0, sizeof(e));
    for (int i = 0; i < ADS8688_MAX_CANAIS; i++) {
        e[i].minimo = 0xFFFF;
    }
    const uint16_t inteiro[] = {0, 32768, 65535, 32770, 100, 32766, 200, 32768};    // 2 canais, 4 quadros
    acumular_estatisticas(inteiro, 8, 2, 0, e);
    CONFERIR(e[0].n == 4 && e[1].n == 4 && e[0].minimo == 0 && e[0].maximo == 65535 && e[0].saturadas == 2);
    CONFERIR(e[1].minimo == 32766 && e[1].maximo == 32770 && e[1].saturadas == 0);
    CONFERIR_PERTO(media_dos_codigos(&e[1]), 32768.0, 1e-9);
    CONFERIR_PERTO(desvio_dos_codigos(&e[1]), sqrt(2.0), 1e-9);

    struct estatistica_canal partes[ADS8688_MAX_CANAIS];
    memset(partes, 0, sizeof(partes));
    for (int i = 0; i < ADS8688_MAX_CANAIS; i++) {
        partes[i].minimo = 0xFFFF;
    }
    acumular_estatisticas(inteiro, 3, 2, 0, partes);                                // um bloco que termina no meio de
    acumular_estatisticas(inteiro + 3, 5, 2, 3, partes);                            // um quadro: o outro segue dali
    CONFERIR(partes[0].n == e[0].n && partes[1].n == e[1].n && partes[0].soma == e[0].soma && partes[1].soma == e[1].soma);

    struct estatistica_canal vazio;
    memset(&vazio, 0, sizeof(vazio));
    CONFERIR(isfinite(media_dos_codigos(&vazio)) && isfinite(desvio_dos_codigos(&vazio)));
    return resultado_dos_testes();
}
