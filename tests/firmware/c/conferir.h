/*
 * Os testes de host dos módulos do ler_adc: asserts simples, sem biblioteca. Cada teste_*.c é um programa, compilado
 * com o módulo e com os sanitizers por tests/firmware/test_modulos_do_ler_adc.py; sai com 1 se algo não bate.
 */
#ifndef TESTE_CONFERIR_H
#define TESTE_CONFERIR_H

#include <stdio.h>

static int conferidas = 0, falhas = 0;

#define CONFERIR(condicao)                                                                    \
    do {                                                                                      \
        conferidas++;                                                                         \
        if (!(condicao)) {                                                                    \
            falhas++;                                                                         \
            printf("%s:%d: não vale: %s\n", __FILE__, __LINE__, #condicao);                   \
        }                                                                                     \
    } while (0)

#define CONFERIR_PERTO(a, b, tolerancia) \
    CONFERIR((double)(a) - (double)(b) <= (tolerancia) && (double)(b) - (double)(a) <= (tolerancia))

__attribute__((unused)) static int resultado_dos_testes(void) {
    printf("%d conferidas, %d falhas\n", conferidas, falhas);
    return falhas == 0 && conferidas > 0 ? 0 : 1;
}

#endif
