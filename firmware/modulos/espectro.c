#include "espectro.h"

#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

// O espectro: o bloco sem a média, um passa-alta Butterworth de 4ª ordem em --de / 2 (tira a fundamental e os
// harmônicos baixos, cujo vazamento pela janela subiria o piso perto de 2 kHz com a rede no fundo de escala), as
// primeiras amostras descartadas (o filtro acomodando) e a média de |FFT|² em segmentos de 16384 amostras com a janela
// Blackman-Harris de 4 termos. O piso de cada banda é a mediana das 50 vizinhas de cada lado (±10 kHz): o piso do ADC
// cai ~15 dB de 2 a 130 kHz (o filtro de ~15 kHz do ADS8688 molda o ruído do PGA), e um piso único acusaria o começo
// da faixa.
//
// Calibrado nas capturas de 23/10/2026 (±2,56 V, 400 kS/s): 60 Hz limpo dá no máximo +3,6 dB acima do piso; o gerador
// desligado ligado ao divisor, +8,8 dB em 18 kHz (captação); 9 kHz com 5 mVpp na entrada do divisor (−70 dBc), +21 dB;
// e um tom de 270 kHz aparece em 130 kHz a 400 kS/s e em 50 kHz a 320 kS/s. Daí o limiar padrão de 15 dB.

#define VERIFICAR_N_FFT 16384u
#define VERIFICAR_BINS (VERIFICAR_N_FFT / 2u + 1u)
#define VERIFICAR_MAX_BANDAS 1300                 // até a Nyquist de 500 kS/s (250 kHz), em bandas de 200 Hz
#define VERIFICAR_VIZINHAS 50                     // bandas de cada lado na mediana do piso local (±10 kHz)
#define VERIFICAR_ALIAS_MAX_HZ 1000000.0          // até onde procurar a frequência verdadeira de uma imagem
// O filtro do ADS8688 (T3f, bench-results.md): 2ª ordem com f0 = 22,811 kHz e Q = 0,5, e um polo em 800 kHz. Só para o
// relatório estimar o nível na entrada; a decisão não depende dele.
#define FILTRO_ADC_F0_HZ 22811.0
#define FILTRO_ADC_Q 0.5001
#define FILTRO_ADC_POLO_HZ 800000.0

static double janela_bh[VERIFICAR_N_FFT];
static double soma_janela2;
static double cos_tab[VERIFICAR_N_FFT / 2u], sin_tab[VERIFICAR_N_FFT / 2u];   // cos e sen de 2πi/N

static void preparar_tabelas_fft(void) {
    static int prontas = 0;
    if (prontas) {
        return;
    }
    const double n = (double)VERIFICAR_N_FFT;
    soma_janela2 = 0.0;
    for (unsigned i = 0; i < VERIFICAR_N_FFT; i++) {
        double x = 2.0 * M_PI * (double)i / n;
        janela_bh[i] = 0.35875 - 0.48829 * cos(x) + 0.14128 * cos(2.0 * x) - 0.01168 * cos(3.0 * x);
        soma_janela2 += janela_bh[i] * janela_bh[i];
    }
    for (unsigned i = 0; i < VERIFICAR_N_FFT / 2u; i++) {
        cos_tab[i] = cos(2.0 * M_PI * (double)i / n);
        sin_tab[i] = sin(2.0 * M_PI * (double)i / n);
    }
    prontas = 1;
}

// FFT complexa iterativa, no lugar, de tamanho m (potência de 2, até VERIFICAR_N_FFT / 2): e^(-j2πk/m) é a tabela de
// N em k·N/m.
static void fft_complexa(double *re, double *im, unsigned m) {
    for (unsigned i = 1, j = 0; i < m; i++) {
        unsigned bit = m >> 1;
        for (; j & bit; bit >>= 1) {
            j ^= bit;
        }
        j ^= bit;
        if (i < j) {
            double t = re[i]; re[i] = re[j]; re[j] = t;
            t = im[i]; im[i] = im[j]; im[j] = t;
        }
    }
    for (unsigned tamanho = 2; tamanho <= m; tamanho <<= 1) {
        unsigned meio = tamanho / 2u, passo = VERIFICAR_N_FFT / tamanho;
        for (unsigned inicio = 0; inicio < m; inicio += tamanho) {
            for (unsigned k = 0; k < meio; k++) {
                double wr = cos_tab[k * passo], wi = -sin_tab[k * passo];
                unsigned a = inicio + k, b = a + meio;
                double tr = re[b] * wr - im[b] * wi, ti = re[b] * wi + im[b] * wr;
                re[b] = re[a] - tr;
                im[b] = im[a] - ti;
                re[a] += tr;
                im[a] += ti;
            }
        }
    }
}

// Soma |X[k]|² (k = 0 a N/2) da FFT real de N amostras: as pares e as ímpares viram uma complexa de N/2 pontos, e a
// separação no fim dá o espectro de N (o dobro de rápido que uma FFT complexa de N com a parte imaginária nula).
static void acumular_potencia(const double *x, double *potencia) {
    static double re[VERIFICAR_N_FFT / 2u], im[VERIFICAR_N_FFT / 2u];
    const unsigned m = VERIFICAR_N_FFT / 2u;
    for (unsigned i = 0; i < m; i++) {
        re[i] = x[2u * i];
        im[i] = x[2u * i + 1u];
    }
    fft_complexa(re, im, m);
    for (unsigned k = 0; k <= m; k++) {
        unsigned a = k % m, b = (m - k) % m;
        double zr = re[a], zi = im[a], cr = re[b], ci = -im[b];           // Z[k] e conj(Z[m-k])
        double er = 0.5 * (zr + cr), ei = 0.5 * (zi + ci);                // a FFT das pares
        double orr = 0.5 * (zi - ci), oi = -0.5 * (zr - cr);              // a das ímpares: (Z[k] - conj(Z[m-k])) / 2j
        double wr = k < m ? cos_tab[k] : -1.0, wi = k < m ? -sin_tab[k] : 0.0;   // e^(-j2πk/N)
        double xr = er + wr * orr - wi * oi, xi = ei + wr * oi + wi * orr;
        potencia[k] += xr * xr + xi * xi;
    }
}

struct biquad {
    double b0, b1, b2, a1, a2, z1, z2;
};

// Passa-alta de 2ª ordem (bilinear, o do "Audio EQ Cookbook"); dois em série com Q 0,5412 e 1,3066 = Butterworth de 4ª.
static void preparar_passa_alta(struct biquad *f, double fc, double fs, double q) {
    double w0 = 2.0 * M_PI * fc / fs, c = cos(w0), alfa = sin(w0) / (2.0 * q), a0 = 1.0 + alfa;
    f->b0 = (1.0 + c) / 2.0 / a0;
    f->b1 = -(1.0 + c) / a0;
    f->b2 = f->b0;
    f->a1 = -2.0 * c / a0;
    f->a2 = (1.0 - alfa) / a0;
    f->z1 = f->z2 = 0.0;
}

static double filtrar(struct biquad *f, double x) {      // forma direta II transposta
    double y = f->b0 * x + f->z1;
    f->z1 = f->b1 * x - f->a1 * y + f->z2;
    f->z2 = f->b2 * x - f->a2 * y;
    return y;
}

static int comparar_double(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static double mediana(double *v, int n) {                 // reordena v
    qsort(v, (size_t)n, sizeof(double), comparar_double);
    return n % 2 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

// O espectro de n códigos de UM canal tomados a fs, em bandas de 200 Hz de 'de' até a Nyquist, e as componentes: as
// bandas vizinhas que ficam limiar_db acima do piso local, agrupadas. Preenche tudo de 'a' menos a taxa.
void analisar_bloco(const uint16_t *amostras, size_t n, double fs, double de, double limiar_db,
                    struct analise_espectral *a) {
    static double potencia[VERIFICAR_BINS];
    static double segmento[VERIFICAR_N_FFT];
    static double soma[VERIFICAR_MAX_BANDAS], nivel_db[VERIFICAR_MAX_BANDAS], piso_db[VERIFICAR_MAX_BANDAS];
    static int bins[VERIFICAR_MAX_BANDAS];
    static double vizinhas[2 * VERIFICAR_VIZINHAS + 1];

    preparar_tabelas_fft();
    memset(potencia, 0, sizeof(potencia));
    double media = 0.0;
    for (size_t i = 0; i < n; i++) {
        media += amostras[i];
    }
    media /= (double)(n ? n : 1u);
    struct biquad f1, f2;
    preparar_passa_alta(&f1, de / 2.0, fs, 0.54119610);
    preparar_passa_alta(&f2, de / 2.0, fs, 1.30656296);
    unsigned cheio = 0;
    int segmentos = 0;
    for (size_t i = 0; i < n; i++) {
        double y = filtrar(&f2, filtrar(&f1, (double)amostras[i] - media));
        if (i < VERIFICAR_DESCARTE) {
            continue;
        }
        segmento[cheio] = y * janela_bh[cheio];
        if (++cheio == VERIFICAR_N_FFT) {
            acumular_potencia(segmento, potencia);
            cheio = 0;
            segmentos++;
        }
    }

    a->fs = fs;
    a->nyquist = fs / 2.0;
    a->segmentos = segmentos;
    a->num_componentes = a->componentes_demais = 0;
    // LSB² rms por bin: um tom de amplitude A soma A²/2 nos bins dele (Parseval com a janela).
    double escala = segmentos ? 2.0 / ((double)VERIFICAR_N_FFT * soma_janela2 * (double)segmentos) : 0.0;
    double resolucao = fs / (double)VERIFICAR_N_FFT;
    int nb = (int)floor((a->nyquist - de) / VERIFICAR_LARGURA_BANDA_HZ);
    nb = nb < 0 ? 0 : nb > VERIFICAR_MAX_BANDAS ? VERIFICAR_MAX_BANDAS : nb;
    a->num_bandas = nb;
    memset(soma, 0, sizeof(soma));
    memset(bins, 0, sizeof(bins));
    for (unsigned k = 1; k + 1u < VERIFICAR_BINS; k++) {
        double f = (double)k * resolucao;
        if (f < de) {
            continue;
        }
        int b = (int)((f - de) / VERIFICAR_LARGURA_BANDA_HZ);
        if (b >= nb) {
            break;
        }
        soma[b] += potencia[k] * escala;
        bins[b]++;
    }
    for (int b = 0; b < nb; b++) {       // a potência média por bin (as bandas têm 8 ou 9 bins)
        double p = bins[b] ? soma[b] / bins[b] : 0.0;
        nivel_db[b] = 10.0 * log10(p > 1e-30 ? p : 1e-30);
    }
    for (int b = 0; b < nb; b++) {
        int c = 0;
        for (int j = b - VERIFICAR_VIZINHAS; j <= b + VERIFICAR_VIZINHAS; j++) {
            if (j != b && j >= 0 && j < nb) {
                vizinhas[c++] = nivel_db[j];
            }
        }
        piso_db[b] = c ? mediana(vizinhas, c) : nivel_db[b];
    }
    for (int i = 0; i < VERIFICAR_MAIS_ALTAS; i++) {
        a->mais_altas_hz[i] = 0.0;
        a->mais_altas_db[i] = -1e9;
    }
    for (int b = 0; b < nb; b++) {        // as mais altas, em ordem (para o -v)
        double e = nivel_db[b] - piso_db[b];
        for (int i = 0; i < VERIFICAR_MAIS_ALTAS; i++) {
            if (e > a->mais_altas_db[i]) {
                for (int j = VERIFICAR_MAIS_ALTAS - 1; j > i; j--) {
                    a->mais_altas_db[j] = a->mais_altas_db[j - 1];
                    a->mais_altas_hz[j] = a->mais_altas_hz[j - 1];
                }
                a->mais_altas_db[i] = e;
                a->mais_altas_hz[i] = de + ((double)b + 0.5) * VERIFICAR_LARGURA_BANDA_HZ;
                break;
            }
        }
    }
    if (nb > 0) {
        static double copia[VERIFICAR_MAX_BANDAS];
        memcpy(copia, piso_db, (size_t)nb * sizeof(double));
        double bins_por_banda = VERIFICAR_LARGURA_BANDA_HZ / resolucao;
        a->piso_mediano_lsb = sqrt(pow(10.0, mediana(copia, nb) / 10.0) * bins_por_banda);
    } else {
        a->piso_mediano_lsb = 0.0;
    }

    for (int b = 0; b < nb;) {
        if (nivel_db[b] - piso_db[b] < limiar_db) {
            b++;
            continue;
        }
        int fim = b;
        while (fim + 1 < nb && nivel_db[fim + 1] - piso_db[fim + 1] >= limiar_db) {
            fim++;
        }
        if (a->num_componentes == VERIFICAR_MAX_COMPONENTES) {
            a->componentes_demais++;
            b = fim + 1;
            continue;
        }
        struct componente_espectral *c = &a->componentes[a->num_componentes++];
        memset(c, 0, sizeof(*c));
        c->f_inicio = de + b * VERIFICAR_LARGURA_BANDA_HZ;
        c->f_fim = de + (fim + 1) * VERIFICAR_LARGURA_BANDA_HZ;
        c->excesso_db = -1e9;
        double total = 0.0;
        for (int j = b; j <= fim; j++) {
            total += soma[j];
            c->excesso_db = fmax(c->excesso_db, nivel_db[j] - piso_db[j]);
        }
        c->rms_lsb = sqrt(total);
        unsigned k0 = (unsigned)ceil(c->f_inicio / resolucao), k1 = (unsigned)(c->f_fim / resolucao), pico = k0;
        for (unsigned k = k0; k <= k1 && k < VERIFICAR_BINS; k++) {
            pico = potencia[k] > potencia[pico] ? k : pico;
        }
        // O vértice da parábola pelos 3 bins em dB: o pico entre os bins (com a Blackman-Harris, erro de ~1 Hz).
        double delta = 0.0;
        if (pico > 0 && pico + 1u < VERIFICAR_BINS && potencia[pico - 1] > 0.0 && potencia[pico + 1] > 0.0) {
            double esq = log(potencia[pico - 1]), meio = log(potencia[pico]), dir = log(potencia[pico + 1]);
            double curva = esq - 2.0 * meio + dir;
            delta = curva < 0.0 ? fmin(0.5, fmax(-0.5, 0.5 * (esq - dir) / curva)) : 0.0;
        }
        c->f_pico = ((double)pico + delta) * resolucao;
        b = fim + 1;
    }
}

// Onde a frequência f aparece amostrada a fs (de 0 a fs/2).
double dobrar_na_nyquist(double f, double fs) {
    double r = fmod(f, fs);
    return r > fs / 2.0 ? fs - r : r;
}

static int tem_componente_entre(const struct analise_espectral *a, double f_inicio, double f_fim) {
    for (int k = 0; k < a->num_componentes; k++) {
        const struct componente_espectral *c = &a->componentes[k];
        if (c->f_fim + VERIFICAR_FOLGA_HZ > f_inicio && c->f_inicio - VERIFICAR_FOLGA_HZ < f_fim) {
            return 1;
        }
    }
    return 0;
}

// Classifica as componentes de cada taxa que tocam [de, ate]: confirmada (na mesma frequência em todas as taxas),
// imagem (um sinal acima da Nyquist desta taxa, em k·fs ± f, cai onde há componente em cada uma das outras) ou só
// nesta taxa. Devolve quantas confirmadas a 1ª taxa tem (as mesmas das outras, contadas uma vez).
int classificar_componentes(struct analise_espectral *a, int num, double de, double ate) {
    int confirmadas = 0;
    for (int i = 0; i < num; i++) {
        for (int k = 0; k < a[i].num_componentes; k++) {
            struct componente_espectral *c = &a[i].componentes[k];
            c->situacao = COMPONENTE_FORA;
            if (c->f_fim <= de || c->f_inicio >= ate) {
                continue;
            }
            int em_todas = 1;
            for (int j = 0; j < num; j++) {
                em_todas = em_todas && (j == i || tem_componente_entre(&a[j], c->f_inicio, c->f_fim));
            }
            if (em_todas) {
                c->situacao = COMPONENTE_CONFIRMADA;
                confirmadas += i == 0;
                continue;
            }
            c->situacao = COMPONENTE_SO_NESTA_TAXA;
            // fs - f < fs + f < 2fs - f < ...: a primeira que explica é a menor frequência possível.
            for (int m = 1; c->situacao == COMPONENTE_SO_NESTA_TAXA && m * a[i].fs - c->f_pico <= VERIFICAR_ALIAS_MAX_HZ;
                 m++) {
                for (int s = -1; s <= 1; s += 2) {
                    double ft = m * a[i].fs + s * c->f_pico;
                    if (ft <= a[i].nyquist || ft > VERIFICAR_ALIAS_MAX_HZ) {
                        continue;
                    }
                    int explica = 1;
                    for (int j = 0; j < num && explica; j++) {
                        double fj = dobrar_na_nyquist(ft, a[j].fs);
                        explica = j == i || tem_componente_entre(&a[j], fj - VERIFICAR_LARGURA_BANDA_HZ / 2.0,
                                                                 fj + VERIFICAR_LARGURA_BANDA_HZ / 2.0);
                    }
                    if (explica) {
                        c->situacao = COMPONENTE_IMAGEM;
                        c->f_verdadeira = ft;
                        break;
                    }
                }
            }
        }
    }
    return confirmadas;
}

// O ganho do filtro do ADS8688 em f (o modelo do T3f).
double ganho_do_filtro_do_adc(double f) {
    double u = f / FILTRO_ADC_F0_HZ, p = f / FILTRO_ADC_POLO_HZ;
    return 1.0 / sqrt(((1.0 - u * u) * (1.0 - u * u) + (u / FILTRO_ADC_Q) * (u / FILTRO_ADC_Q)) * (1.0 + p * p));
}
