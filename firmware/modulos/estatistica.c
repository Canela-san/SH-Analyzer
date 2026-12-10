#include "estatistica.h"

#include <stddef.h>
#include <stdint.h>

// Acumula um bloco. As amostras vêm intercaladas e o bloco não tem um número inteiro de varreduras (1.048.576 não é
// múltiplo de 3, 5, 6 nem 7 canais): a posição de cada amostra é a do ARQUIVO, (ja_gravadas + i) % num_canais.
void acumular_estatisticas(const uint16_t *amostras, size_t n, int num_canais, unsigned long long ja_gravadas,
                           struct estatistica_canal *e) {
    size_t fase = (size_t)(ja_gravadas % (unsigned long long)num_canais);
    for (int p = 0; p < num_canais; p++) {
        uint16_t minimo = e[p].minimo, maximo = e[p].maximo;
        uint64_t saturadas = 0, contadas = 0;
        int64_t soma = 0;
        double soma2 = 0.0;
        for (size_t i = ((size_t)p + (size_t)num_canais - fase) % (size_t)num_canais; i < n; i += (size_t)num_canais) {
            uint16_t codigo = amostras[i];
            minimo = codigo < minimo ? codigo : minimo;
            maximo = codigo > maximo ? codigo : maximo;
            saturadas += (codigo == 0u) | (codigo == 0xFFFFu);
            int32_t x = (int32_t)codigo - 32768;
            soma += x;
            soma2 += (double)x * (double)x;
            contadas++;
        }
        e[p].minimo = minimo;
        e[p].maximo = maximo;
        e[p].saturadas += saturadas;
        e[p].n += contadas;
        e[p].soma += soma;
        e[p].soma2 += soma2;
    }
}

double media_dos_codigos(const struct estatistica_canal *e) {
    return e->n ? 32768.0 + (double)e->soma / (double)e->n : 0.0;
}

double desvio_dos_codigos(const struct estatistica_canal *e) {
    if (e->n == 0) {
        return 0.0;
    }
    double media = (double)e->soma / (double)e->n;
    double variancia = e->soma2 / (double)e->n - media * media;
    double raiz = variancia > 0.0 ? variancia : 0.0;
    // Newton: o <math.h> pediria -lm no Makefile só para esta raiz.
    if (raiz > 0.0) {
        double x = raiz > 1.0 ? raiz : 1.0;
        for (int k = 0; k < 60; k++) {
            x = 0.5 * (x + raiz / x);
        }
        raiz = x;
    }
    return raiz;
}
