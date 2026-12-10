#include "gravacao.h"

#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "../memoria_pru.h"
#include "cabecalho.h"
#include "estatistica.h"
#include "execucao.h"
#include "parsing.h"
#include "pru.h"
#include "relatorio.h"
#include "saida.h"
#include "terminal.h"

// [BLOCO CONFIGURÁVEL, 05/12/2026]
// A thread principal só COPIA: vê o buffer pronto, copia-o da DDR para uma vaga da fila, lê os contadores e devolve o
// buffer à PRU. Gravar (no cartão, ou no stdout da saída contínua) é de outra thread, que esvazia a fila. Um cartão ou
// um cabo USB que trave por alguns segundos enche a fila, e não o buffer da PRU. Antes, a folga contra essa trava era o
// outro buffer (~2 blocos: 5 s a 400 kS/s com o bloco de 1.048.576 amostras); com o bloco de 0,25 s ela seria de meio
// segundo. A fila tem até FILA_BYTES (~40 s a 400 kS/s; ~14 min a 20 kS/s), qualquer que seja o tamanho do bloco.
#define FILA_BYTES (32u * 1024u * 1024u)
#define FILA_BLOCOS_MIN 4u
#define FILA_BLOCOS_MAX 4096u

// A fila, com a memória tocada (alocada de verdade antes de a PRU começar: nada de faltar memória no meio da
// captura). Com pouca memória livre, uma fila menor. 0, ou -1 com o erro impresso.
int abrir_fila(struct fila_de_blocos *f, size_t bytes_por_bloco, uint32_t memoria_disponivel_kib) {
    memset(f, 0, sizeof(*f));
    size_t teto = FILA_BYTES;
    if (memoria_disponivel_kib != VALOR_DESCONHECIDO && (size_t)memoria_disponivel_kib / 4u * 1024u < teto) {
        teto = (size_t)memoria_disponivel_kib / 4u * 1024u;      // no máximo 1/4 da memória livre
    }
    size_t capacidade = teto / bytes_por_bloco;
    capacidade = capacidade < FILA_BLOCOS_MIN ? FILA_BLOCOS_MIN : capacidade > FILA_BLOCOS_MAX ? FILA_BLOCOS_MAX : capacidade;
    for (; capacidade >= 2u && f->memoria == NULL; capacidade /= 2u) {
        f->memoria = malloc(capacidade * bytes_por_bloco);
        if (f->memoria != NULL) {
            f->capacidade = (unsigned)capacidade;
        }
    }
    f->blocos = f->memoria != NULL ? calloc(f->capacidade, sizeof(*f->blocos)) : NULL;
    if (f->blocos == NULL) {
        erro("não deu para reservar a memória da fila de gravação (%zu bytes por bloco).", bytes_por_bloco);
        free(f->memoria);
        return -1;
    }
    memset(f->memoria, 0, (size_t)f->capacidade * bytes_por_bloco);
    for (unsigned k = 0; k < f->capacidade; k++) {
        f->blocos[k].amostras = f->memoria + (size_t)k * (bytes_por_bloco / sizeof(uint16_t));
    }
    pthread_mutex_init(&f->trava, NULL);
    pthread_cond_init(&f->mudou, NULL);
    return 0;
}

void fechar_fila(struct fila_de_blocos *f) {
    pthread_cond_destroy(&f->mudou);
    pthread_mutex_destroy(&f->trava);
    free(f->blocos);
    free(f->memoria);
}

// A próxima vaga (a thread principal copia o bloco nela e chama publicar_na_fila), esperando a gravação liberar uma
// se a fila está cheia. NULL: a captura vai parar (a gravação parou, ou um sinal chegou durante a espera).
struct bloco_da_fila *vaga_da_fila(struct fila_de_blocos *f) {
    pthread_mutex_lock(&f->trava);
    while (f->quantos == f->capacidade && !f->gravacao_parou && manter_execucao) {
        f->encheu = 1;
        struct timespec ate;
        clock_gettime(CLOCK_REALTIME, &ate);
        ate.tv_nsec += 50000000L;                    // de 50 em 50 ms, para ver um sinal
        if (ate.tv_nsec >= 1000000000L) {
            ate.tv_sec++;
            ate.tv_nsec -= 1000000000L;
        }
        pthread_cond_timedwait(&f->mudou, &f->trava, &ate);
    }
    struct bloco_da_fila *vaga = NULL;
    if (!f->gravacao_parou && f->quantos < f->capacidade) {
        vaga = &f->blocos[(f->primeiro + f->quantos) % f->capacidade];
    }
    pthread_mutex_unlock(&f->trava);
    return vaga;
}

void publicar_na_fila(struct fila_de_blocos *f) {
    pthread_mutex_lock(&f->trava);
    f->quantos++;
    if (f->quantos > f->maior_ocupacao) {
        f->maior_ocupacao = f->quantos;
    }
    pthread_cond_broadcast(&f->mudou);
    pthread_mutex_unlock(&f->trava);
}

int a_gravacao_parou(struct fila_de_blocos *f) {
    pthread_mutex_lock(&f->trava);
    int parou = f->gravacao_parou;
    pthread_mutex_unlock(&f->trava);
    return parou;
}

void nada_mais_na_fila(struct fila_de_blocos *f) {
    pthread_mutex_lock(&f->trava);
    f->sem_mais_blocos = 1;
    pthread_cond_broadcast(&f->mudou);
    pthread_mutex_unlock(&f->trava);
}

// O bloco mais antigo da fila, esperando um chegar. NULL: a fila acabou (vazia e sem mais blocos). ocupacao: os
// blocos na fila agora (com este); encheu: a thread principal esperou uma vaga desde a última vez (zerado aqui).
static struct bloco_da_fila *proximo_da_fila(struct fila_de_blocos *f, unsigned *ocupacao, int *encheu) {
    pthread_mutex_lock(&f->trava);
    while (f->quantos == 0 && !f->sem_mais_blocos) {
        pthread_cond_wait(&f->mudou, &f->trava);
    }
    struct bloco_da_fila *bloco = f->quantos > 0 ? &f->blocos[f->primeiro] : NULL;
    *ocupacao = f->quantos;
    *encheu = f->encheu;
    f->encheu = 0;
    pthread_mutex_unlock(&f->trava);
    return bloco;
}

static void liberar_da_fila(struct fila_de_blocos *f) {
    pthread_mutex_lock(&f->trava);
    f->primeiro = (f->primeiro + 1u) % f->capacidade;
    f->quantos--;
    pthread_cond_broadcast(&f->mudou);
    pthread_mutex_unlock(&f->trava);
}

static void parar_a_gravacao(struct fila_de_blocos *f) {
    pthread_mutex_lock(&f->trava);
    f->gravacao_parou = 1;
    pthread_cond_broadcast(&f->mudou);
    pthread_mutex_unlock(&f->trava);
}

// A thread de gravação: cada bloco da fila vai para o disco (ou para o stdout), na ordem, com as estatísticas, o CRC,
// a conferência da integridade e a linha de progresso. Um erro para a captura inteira (parar_a_gravacao). Depois de um
// sinal, ela esvazia a fila: os blocos já copiados são da captura e vão para o arquivo.
void *gravar_os_blocos(void *argumento) {
    struct gravacao *g = argumento;
    sigset_t todos;
    sigfillset(&todos);
    pthread_sigmask(SIG_BLOCK, &todos, NULL);        // os sinais (Ctrl+C, o Parar) ficam com a thread principal
    const struct configuracao *config = g->config;
    struct resultado *r = g->resultado;
    struct bloco_da_fila *bloco;
    unsigned ocupacao;
    int encheu;
    while ((bloco = proximo_da_fila(g->fila, &ocupacao, &encheu)) != NULL) {
        if (encheu) {
            aviso("a fila de gravação encheu (%u blocos, %.0f s): o %s não acompanhou a captura. Se a PRU encher os "
                  "dois buffers antes de uma vaga, o fim acusa os buffers sobrescritos.", g->fila->capacidade,
                  g->fila->capacidade * g->segundos_por_bloco, config->continua ? "envio" : "disco");
        }
        const uint16_t *amostras = bloco->amostras;
        int mudo = amostras_todas_iguais(amostras, AMOSTRAS_CONFERIDAS_ADC_MUDO);
        size_t gravadas = config->amostras_por_bloco;
        double comeco = segundos_monotonicos();
        int falhou = config->continua
                     ? enviar(g->fluxo, amostras, g->bytes_por_bloco) != 0
                     : (gravadas = fwrite(amostras, sizeof(uint16_t), config->amostras_por_bloco, g->arquivo))
                       != config->amostras_por_bloco;
        int erro_da_gravacao = errno;
        double gasto = segundos_monotonicos() - comeco;
        r->pior_gravacao_s = gasto > r->pior_gravacao_s ? gasto : r->pior_gravacao_s;
        r->soma_gravacao_s += gasto;
        if (falhou && config->continua && saida_se_foi(erro_da_gravacao)) {
            if (erro_da_gravacao == EPIPE) {
                erro("a saída fechou no bloco %llu: quem recebia a captura parou (a conexão caiu?). A captura "
                     "foi encerrada; do outro lado, ela vai até o último bloco que chegou inteiro.", r->blocos + 1);
            } else {
                erro("a saída não andou por %.0f s no bloco %llu: quem recebia a captura sumiu (a conexão caiu "
                     "sem aviso?). A captura foi encerrada; do outro lado, ela vai até o último bloco que chegou "
                     "inteiro.", manter_execucao ? ESPERA_DA_SAIDA_S : ESPERA_DA_SAIDA_PARANDO_S, r->blocos + 1);
            }
            r->saida_fechada = 1;
            manter_execucao = 0;
            parar_a_gravacao(g->fila);
            break;
        }
        if (falhou) {
            erro("a gravação do bloco %llu parou em %zu de %u amostras (%s): disco cheio? A captura foi "
                 "encerrada.", r->blocos + 1, gravadas, config->amostras_por_bloco, strerror(erro_da_gravacao));
            r->erro_escrita = 1;
            manter_execucao = 0;
            parar_a_gravacao(g->fila);
            break;
        }
        acumular_estatisticas(amostras, config->amostras_por_bloco, config->num_canais, r->amostras, r->canais);
        r->blocos++;
        r->amostras += gravadas;
        g->crc_amostras = atualizar_crc32(g->crc_amostras, amostras, g->bytes_por_bloco);
        g->fim_captura = bloco->visto_no_relogio;
        // [11/11/2026] O relógio da taxa medida é o do instante em que o bloco foi VISTO pronto (a thread principal o
        // marca antes da cópia), e não o de depois da gravação.
        g->instante_ultimo = bloco->visto;
        if (r->blocos == 1) {
            g->instante_primeiro = bloco->visto;
        }
        conferir_integridade(&bloco->contadores, g->integridade);
        if (progresso_json) {
            char saturadas_json[200];
            unsigned long long saturadas[ADS8688_MAX_CANAIS];
            for (int k = 0; k < config->num_canais; k++) {
                saturadas[k] = (unsigned long long)r->canais[k].saturadas;
            }
            const struct contadores_integridade *c = g->integridade;
            progresso("bloco", ",\"bloco\":%llu,\"blocos\":%llu,\"amostras\":%llu,\"t_s\":%.6f,"
                      "\"gravacao_ms\":%.1f,\"fila\":%u,\"amostras_atrasadas\":%u,\"buffers_sobrescritos\":%u,"
                      "\"quadros_preambulo_ruim\":%u,\"folga_minima_ciclos\":%u,\"atraso_maximo_ciclos\":%u,"
                      "\"divergencias_fase_a\":%u,\"divergencias_fase_c\":%u,\"ciclos_rebase\":%u,"
                      "\"saturadas\":%s",
                      r->blocos, config->blocos, r->amostras, bloco->visto - g->instante_da_largada,
                      1e3 * gasto, ocupacao, c->amostras_atrasadas, c->buffers_sobrescritos,
                      c->quadros_preambulo_ruim, c->folga_minima_ciclos, c->atraso_maximo_ciclos,
                      c->divergencias_fase_a, c->divergencias_fase_c, g->ctrl->ciclos_rebase,
                      lista_json(saturadas_json, sizeof(saturadas_json), saturadas, config->num_canais));
        }
        if (mudo) {
            g->valor_mudo = amostras[0];
            r->adc_mudo = 1;
            manter_execucao = 0;
            parar_a_gravacao(g->fila);
            break;
        }
        if (!terminal_stdout) {
            detalhe("bloco %llu gravado (buffer %c, %.0f ms; %u na fila)", r->blocos, 'A' + bloco->buffer,
                    1e3 * gasto, ocupacao - 1u);
        }
        mostrar_progresso(r->blocos, config->blocos, g->segundos_por_bloco);
        liberar_da_fila(g->fila);
    }
    return NULL;
}
