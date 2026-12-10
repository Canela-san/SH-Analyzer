/*
 * A fila de blocos na RAM e a thread que os grava no arquivo ou na saída contínua.
 */
#ifndef LER_ADC_GRAVACAO_H
#define LER_ADC_GRAVACAO_H

#include <pthread.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>

#include "../memoria_pru.h"
#include "parsing.h"
#include "pru.h"
#include "relatorio.h"

struct bloco_da_fila {
    uint16_t *amostras;
    double visto;                              // segundos_monotonicos() quando o bloco foi visto pronto
    struct timespec visto_no_relogio;          // o mesmo instante, no relógio do sistema
    struct contadores_integridade contadores;  // lidos com a cópia, antes de devolver o buffer à PRU
    unsigned buffer;                           // 0 ou 1 (o A ou o B)
};

struct fila_de_blocos {
    pthread_mutex_t trava;
    pthread_cond_t mudou;
    struct bloco_da_fila *blocos;
    uint16_t *memoria;
    unsigned capacidade, primeiro, quantos, maior_ocupacao;
    int sem_mais_blocos;      // a thread principal não põe mais nada: a gravação esvazia a fila e termina
    int gravacao_parou;       // a gravação falhou (o disco, a saída, o ADC mudo): a thread principal para de copiar
    int encheu;               // a thread principal esperou uma vaga (a gravação não acompanhou): o aviso, uma vez
};

// O que a thread de gravação recebe e o que ela produz (a thread principal só lê o produto depois do join).
struct gravacao {
    struct fila_de_blocos *fila;
    const struct configuracao *config;
    volatile struct shared_control *ctrl;
    int fluxo;
    FILE *arquivo;
    size_t bytes_por_bloco;
    double segundos_por_bloco, instante_da_largada;
    struct resultado *resultado;
    struct contadores_integridade *integridade;
    uint32_t crc_amostras;
    struct timespec fim_captura;
    double instante_primeiro, instante_ultimo;
    uint16_t valor_mudo;
};

int abrir_fila(struct fila_de_blocos *f, size_t bytes_por_bloco, uint32_t memoria_disponivel_kib);
void fechar_fila(struct fila_de_blocos *f);
struct bloco_da_fila *vaga_da_fila(struct fila_de_blocos *f);
void publicar_na_fila(struct fila_de_blocos *f);
int a_gravacao_parou(struct fila_de_blocos *f);
void nada_mais_na_fila(struct fila_de_blocos *f);
void *gravar_os_blocos(void *argumento);

#endif
