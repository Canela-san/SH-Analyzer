/*
 * O fuzzer da linha de comando do ler_adc: cada linha da entrada é um argumento. Não pode estourar a memória nem ter
 * comportamento indefinido, e o que for aceito tem de ser uma captura possível. Com o clang, é o libFuzzer (a busca
 * longa de toda noite); com o gcc, o sem_libfuzzer.c passa as sementes e mudanças sorteadas delas.
 */
#include "modulos/parsing.h"

#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "memoria_pru.h"
#include "modulos/cabecalho.h"
#include "modulos/constantes.h"

#define MAX_ARGUMENTOS 64

static void tem_de_valer(int condicao, const char *qual) {
    if (!condicao) {
        fprintf(stderr, "a configuração aceita não vale: %s\n", qual);
        abort();
    }
}
#define VALE(condicao) tem_de_valer((condicao), #condicao)

int LLVMFuzzerTestOneInput(const uint8_t *dados, size_t tamanho);

int LLVMFuzzerTestOneInput(const uint8_t *dados, size_t tamanho) {
    char *texto = malloc(tamanho + 1), *argv[MAX_ARGUMENTOS + 1];
    if (texto == NULL) {
        return 0;
    }
    memcpy(texto, dados, tamanho);
    texto[tamanho] = '\0';
    char programa[] = "ler_adc";
    int argc = 0;
    argv[argc++] = programa;
    for (char *p = texto, *fim; p != NULL && argc < MAX_ARGUMENTOS; p = fim) {
        fim = strchr(p, '\n');
        if (fim != NULL) {
            *fim++ = '\0';
        }
        argv[argc++] = p;
    }
    argv[argc] = NULL;

    struct configuracao c;
    if (analisar_argumentos(argc, argv, &c) == SAIDA_OK) {
        VALE(c.frequencia >= 1 && c.frequencia <= FREQUENCIA_MAXIMA_HZ && c.ticks == PRU_CLOCK_HZ / c.frequencia);
        VALE(c.num_canais >= 1 && c.num_canais <= ADS8688_MAX_CANAIS);
        uint32_t mascara = 0;
        for (int k = 0; k < c.num_canais; k++) {
            VALE(c.canais[k] >= 0 && c.canais[k] < ADS8688_MAX_CANAIS);
            VALE(k == 0 || c.canais[k] > c.canais[k - 1]);
            VALE(c.faixas[k] < FAIXA_ADC_NUM_CODIGOS && c.grandezas[k] <= GRANDEZA_TEMPERATURA);
            VALE(memchr(c.sondas[k], '\0', sizeof(c.sondas[k])) != NULL);
            VALE(isfinite(c.ganhos[k]) && c.ganhos[k] >= 0.0);
            mascara |= 1u << c.canais[k];
        }
        VALE(c.mascara == mascara);
        VALE(c.amostras_por_bloco >= AMOSTRAS_POR_BUFFER_MIN && c.amostras_por_bloco <= SAMPLES_PER_BUFFER);
        VALE(isfinite(c.duracao_pedida) && c.duracao_pedida >= 0.0);
        VALE(c.duracao_pedida == 0.0 || (double)c.blocos * c.amostras_por_bloco >= c.duracao_pedida * c.frequencia * 0.999999);
        VALE(c.arquivo != NULL && c.arquivo[0] != '\0');
        VALE(c.titulo == NULL || strlen(c.titulo) < CABECALHO_TITULO_TAMANHO);
        VALE(c.descricao == NULL || strlen(c.descricao) < CABECALHO_DESCRICAO_TAMANHO);
    }
    free(texto);
    return 0;
}
