/*
 * O lugar do libFuzzer sem o clang (a CI de cada push e o computador): passa cada semente e N mudanças sorteadas
 * delas pelo alvo, com os mesmos sanitizers. uso: PROGRAMA N SEMENTE...
 */
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAIOR 16384u

int LLVMFuzzerTestOneInput(const uint8_t *dados, size_t tamanho);

static uint32_t estado = 2463534242u;                // xorshift: a mesma sequência em toda rodada

static uint32_t sorteio(uint32_t n) {
    estado ^= estado << 13;
    estado ^= estado >> 17;
    estado ^= estado << 5;
    return estado % n;
}

static size_t mudar(uint8_t *dados, size_t tamanho) {
    static const char *const PEDACOS[] = {"nan", "inf", "-1", "0", "99999999999999999999", "1e308", ",", ":", "\n", "\xff"};
    for (uint32_t vezes = 1 + sorteio(4); vezes > 0; vezes--) {
        size_t onde = tamanho > 0 ? sorteio((uint32_t)tamanho) : 0;
        switch (sorteio(4)) {
            case 0:
                if (tamanho > 0) {
                    dados[onde] ^= (uint8_t)(1u << sorteio(8));
                }
                break;
            case 1:
                tamanho = onde;                      // cortado aqui
                break;
            case 2: {
                const char *p = PEDACOS[sorteio(sizeof(PEDACOS) / sizeof(PEDACOS[0]))];
                size_t n = strlen(p);
                if (tamanho + n <= MAIOR) {
                    memmove(dados + onde + n, dados + onde, tamanho - onde);
                    memcpy(dados + onde, p, n);       // NOLINT(bugprone-not-null-terminated-result): bytes, não texto
                    tamanho += n;
                }
                break;
            }
            default:
                if (tamanho > 0) {
                    dados[onde] = (uint8_t)sorteio(256);
                }
        }
    }
    return tamanho;
}

int main(int argc, char *argv[]) {
    static uint8_t semente[MAIOR], dados[MAIOR];
    long rodadas = argc > 1 ? strtol(argv[1], NULL, 10) : 0;
    for (int i = 2; i < argc; i++) {
        FILE *f = fopen(argv[i], "rb");
        if (f == NULL) {
            perror(argv[i]);
            return 1;
        }
        size_t tamanho = fread(semente, 1, sizeof(semente), f);
        fclose(f);
        LLVMFuzzerTestOneInput(semente, tamanho);
        for (long k = 0; k < rodadas; k++) {
            memcpy(dados, semente, tamanho);
            size_t mudado = mudar(dados, tamanho);
            uint8_t *exato = malloc(mudado > 0 ? mudado : 1);   // do tamanho certo: o ASan vê a leitura além do fim
            if (exato == NULL) {
                return 1;
            }
            memcpy(exato, dados, mudado);
            LLVMFuzzerTestOneInput(exato, mudado);
            free(exato);
        }
    }
    return argc > 2 ? 0 : 1;
}
