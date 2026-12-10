#include "resumo.h"

#include <errno.h>
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../memoria_pru.h"
#include "cabecalho.h"
#include "constantes.h"
#include "parsing.h"
#include "terminal.h"

// Lê o cabeçalho e as primeiras N amostras brutas do .bin e escreve uma linha por canal, na ordem do cabeçalho:
//     canal mínimo máximo média rms_ac vpp saturadas constante frequência
// em volts no pino e em Hz. A frequência vem das subidas pelo meio do sinal (entre o mínimo e o máximo), com 10 % do
// pico a pico de histerese e interpoladas entre duas amostras; "nan" sem um sinal periódico claro (menos de 16 LSB de
// pico a pico ou menos de 4 subidas). São os números do medir_sinal e do estatisticas_do_canal do coleta/comum.sh (o
// od e o awk, ~0,6 s por captura no computador e bem mais no Cortex-A8), em duas passadas pelo arquivo, sem guardar as
// amostras. tests/firmware/test_ler_adc_resumo.py confere os dois contra o NumPy.
#define RESUMO_AMOSTRAS_PADRAO 262144ull
#define RESUMO_LOTE 65536u               // amostras brutas lidas de uma vez

struct canal_do_resumo {
    uint64_t n, saturadas;
    int minimo, maximo;
    double soma, soma2;
    // a segunda passada: as subidas pelo meio
    double meio, histerese, t0, t1;
    int anterior, armado;
    uint64_t subidas, indice;
};

static void imprimir_ajuda_resumo(const char *argv0) {
    const char *programa = strrchr(argv0, '/') ? strrchr(argv0, '/') + 1 : argv0;
    printf("%sUso:%s ./%s resumo ARQUIVO.bin [opções]\n"
           "\n"
           "O sinal de cada canal de uma captura, sem a placa: uma linha por canal, na ordem do cabeçalho,\n"
           "  canal mínimo máximo média rms_ac vpp saturadas constante frequência\n"
           "em volts no pino e em Hz (\"nan\" sem um sinal periódico claro; constante = 1: o ADC mudo).\n"
           "\n"
           "%sOpções%s\n"
           "  --amostras N   as primeiras N amostras brutas, de todos os canais (padrão: %llu; 0 = todas)\n"
           "  --canal C      só o canal C\n"
           "  --faixa V      a faixa total em volts, no lugar da do cabeçalho (20.48, 10.24 ou 5.12)\n"
           "  --taxa HZ      a taxa total, no lugar da pedida no cabeçalho\n"
           "  -h, --help     esta ajuda\n",
           ansi(stdout, NEGRITO), fim_ansi(stdout), programa, ansi(stdout, NEGRITO), fim_ansi(stdout),
           RESUMO_AMOSTRAS_PADRAO);
}

// Uma passada pelas primeiras ``limite`` amostras brutas (0 = todas): a primeira junta o mínimo, o máximo e as somas;
// a segunda, as subidas. Devolve 0, ou -1 com o erro impresso.
static int passar_pelo_resumo(FILE *f, long inicio, uint64_t limite, uint32_t nc, struct canal_do_resumo *c,
                              int segunda, const char *caminho) {
    static uint16_t lote[RESUMO_LOTE];
    if (fseek(f, inicio, SEEK_SET) != 0) {
        erro("não deu para ler %s: %s.", caminho, strerror(errno));
        return -1;
    }
    uint64_t k = 0;
    while (limite == 0 || k < limite) {
        size_t pedir = RESUMO_LOTE;
        if (limite != 0 && limite - k < pedir) {
            pedir = (size_t)(limite - k);
        }
        size_t lidas = fread(lote, sizeof(uint16_t), pedir, f);
        for (size_t j = 0; j < lidas; j++, k++) {
            struct canal_do_resumo *x = &c[k % nc];
            int v = lote[j];
            if (!segunda) {
                if (x->n == 0 || v < x->minimo) x->minimo = v;
                if (x->n == 0 || v > x->maximo) x->maximo = v;
                x->soma += v;
                x->soma2 += (double)v * v;
                x->saturadas += (v == 0 || v == 65535);
                x->n++;
                continue;
            }
            if (x->histerese > 0 && x->indice > 0) {
                if (x->anterior < x->meio - x->histerese) x->armado = 1;
                if (x->armado && x->anterior < x->meio && v >= x->meio) {
                    double t = (double)(x->indice - 1) + (x->meio - x->anterior) / (double)(v - x->anterior);
                    if (x->subidas == 0) x->t0 = t;
                    x->t1 = t;
                    x->subidas++;
                    x->armado = 0;
                }
            }
            x->anterior = v;
            x->indice++;
        }
        if (lidas < pedir) {
            if (ferror(f)) {
                erro("não deu para ler %s: %s.", caminho, strerror(errno));
                return -1;
            }
            break;                         // o fim do arquivo (uma captura mais curta que N)
        }
    }
    return 0;
}

int executar_resumo(int argc, char *argv[], const char *programa) {
    const char *caminho = NULL;
    uint64_t limite = RESUMO_AMOSTRAS_PADRAO;
    int so_canal = -1;
    double faixa = 0.0, taxa = 0.0;
    for (int i = 1; i < argc; i++) {
        const char *a = argv[i], *v = NULL;
        if (strcmp(a, "-h") == 0 || strcmp(a, "--help") == 0) {
            imprimir_ajuda_resumo(programa);
            return SAIDA_OK;
        }
        if (a[0] != '-') {
            if (caminho != NULL) {
                erro("argumento a mais: '%s' (o resumo lê um .bin só; veja resumo --help).", a);
                return SAIDA_USO;
            }
            caminho = a;
            continue;
        }
        if (strcmp(a, "--amostras") != 0 && strcmp(a, "--canal") != 0 && strcmp(a, "--faixa") != 0
            && strcmp(a, "--taxa") != 0) {
            erro("opção desconhecida '%s' para o resumo (veja resumo --help).", a);
            return SAIDA_USO;
        }
        if ((v = valor_da_opcao(argc, argv, &i)) == NULL) {
            return SAIDA_USO;
        }
        char *fim;
        if (strcmp(a, "--amostras") == 0) {
            errno = 0;
            unsigned long long n = strtoull(v, &fim, 10);
            if (fim == v || *fim != '\0' || errno != 0 || v[0] == '-') {
                erro("--amostras '%s': use um inteiro (0 = todas).", v);
                return SAIDA_USO;
            }
            limite = n;
        } else if (strcmp(a, "--canal") == 0) {
            long n = strtol(v, &fim, 10);
            if (fim == v || *fim != '\0' || n < 0 || n >= ADS8688_MAX_CANAIS) {
                erro("--canal '%s': use um canal de 0 a %d.", v, ADS8688_MAX_CANAIS - 1);
                return SAIDA_USO;
            }
            so_canal = (int)n;
        } else {
            double x = strtod(v, &fim);
            if (fim == v || *fim != '\0' || !(x > 0) || !isfinite(x)) {
                erro("%s '%s': use um número positivo.", a, v);
                return SAIDA_USO;
            }
            *(strcmp(a, "--faixa") == 0 ? &faixa : &taxa) = x;
        }
    }
    if (caminho == NULL) {
        erro("falta o .bin (./ler_adc resumo ARQUIVO.bin; veja resumo --help).");
        return SAIDA_USO;
    }
    FILE *f = fopen(caminho, "rb");
    if (f == NULL) {
        erro("não deu para abrir %s: %s.", caminho, strerror(errno));
        return SAIDA_ERRO;
    }
    struct cabecalho_arquivo_campos cab;
    if (fread(&cab, sizeof(cab), 1, f) != 1 || memcmp(cab.magic, CABECALHO_MAGIC, 4) != 0) {
        erro("%s não é um .bin do ler_adc (o cabeçalho não começa com SHAN).", caminho);
        fclose(f);
        return SAIDA_ERRO;
    }
    uint32_t tamanho = cab.versao_cabecalho >= 9 ? cab.tamanho_cabecalho : CABECALHO_TAMANHO_V8;
    uint32_t nc = cab.num_canais;
    if (nc < 1 || nc > ADS8688_MAX_CANAIS || tamanho < CABECALHO_TAMANHO_V8 || tamanho > (1u << 20)) {
        erro("%s: o cabeçalho não vale (%u canais, %u bytes).", caminho, nc, tamanho);
        fclose(f);
        return SAIDA_ERRO;
    }
    int posicao = -1;
    for (uint32_t k = 0; k < nc; k++) {
        posicao = (int)cab.lista_canais[k] == so_canal ? (int)k : posicao;
    }
    if (so_canal >= 0 && posicao < 0) {
        erro("o canal %d não está na captura %s.", so_canal, caminho);
        fclose(f);
        return SAIDA_USO;
    }
    struct canal_do_resumo c[ADS8688_MAX_CANAIS];
    memset(c, 0, sizeof(c));
    int codigo = SAIDA_OK;
    if (passar_pelo_resumo(f, (long)tamanho, limite, nc, c, 0, caminho) != 0) {
        codigo = SAIDA_ERRO;
    } else {
        for (uint32_t k = 0; k < nc; k++) {
            int pp = c[k].maximo - c[k].minimo;
            c[k].meio = (c[k].minimo + c[k].maximo) / 2.0;
            c[k].histerese = c[k].n > 0 && pp >= 16 ? 0.1 * pp : 0.0;
        }
        if (passar_pelo_resumo(f, (long)tamanho, limite, nc, c, 1, caminho) != 0) {
            codigo = SAIDA_ERRO;
        }
    }
    fclose(f);
    if (codigo != SAIDA_OK) {
        return codigo;
    }
    double taxa_por_canal = (taxa > 0 ? taxa : (double)cab.frequencia_hz) / nc;
    for (uint32_t k = 0; k < nc; k++) {
        if (posicao >= 0 && (int)k != posicao) {
            continue;
        }
        struct canal_do_resumo *x = &c[k];
        double span = faixa;
        if (span <= 0) {
            uint8_t cf = cab.versao_cabecalho >= 3 ? cab.faixa_adc_por_canal[k] : FAIXA_ADC_NAO_USADA;
            span = cf < FAIXA_ADC_NUM_CODIGOS ? FAIXA_ADC_ESPAN_V[cf] : FAIXA_ADC_ESPAN_V[FAIXA_ADC_PADRAO];
        }
        if (x->n == 0) {
            printf("%u nan nan nan nan nan 0 1 nan\n", cab.lista_canais[k]);
            continue;
        }
        double lsb = span / 65536.0, media = x->soma / (double)x->n;
        double var = x->soma2 / (double)x->n - media * media;
        if (var < 0) var = 0;
        printf("%u %.6f %.6f %.6f %.6f %.6f %llu %d ", cab.lista_canais[k], (x->minimo - 32768) * lsb,
               (x->maximo - 32768) * lsb, (media - 32768) * lsb, sqrt(var) * lsb, (x->maximo - x->minimo) * lsb,
               (unsigned long long)x->saturadas, x->maximo == x->minimo);
        if (x->subidas >= 4 && x->t1 > x->t0 && taxa_por_canal > 0) {
            printf("%.3f\n", (double)(x->subidas - 1) * taxa_por_canal / (x->t1 - x->t0));
        } else {
            printf("nan\n");
        }
    }
    return SAIDA_OK;
}
