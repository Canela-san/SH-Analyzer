#include "trava.h"

#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <time.h>
#include <unistd.h>

#include "constantes.h"
#include "execucao.h"
#include "saida.h"
#include "terminal.h"

#ifndef CAMINHO_DA_TRAVA
#define CAMINHO_DA_TRAVA "/run/lock/ler_adc.lock"    // os testes põem outro (tests/apoio/pru_falsa.py)
#endif

// AQ-01 do docs/master-plan.md (a F16 do docs/improvement-proposals.md).
// Em 12/11/2026, dois ler_adc na mesma PRU gravaram blocos um do outro, com "Captura concluída". Cada um reinicia e
// reconfigura a PRU e lê as mesmas flags de buffer pronto. A trava é um flock em CAMINHO_DA_TRAVA, pego antes de tocar
// na PRU e solto pelo sistema quando o processo acaba (também num kill -9 ou numa queda: não sobra trava velha). Dentro
// do arquivo, quem a tem: o pid, o arquivo e o instante, para a mensagem de quem espera e para a interface.

// "pid 1234, X.bin, desde 02:27:07", de quem está com a trava (o que o arquivo dela diz).
static void descrever_o_dono_da_trava(int fd, char *texto, size_t tamanho) {
    char bruto[512] = "";
    ssize_t n = pread(fd, bruto, sizeof(bruto) - 1u, 0);
    bruto[n > 0 ? n : 0] = '\0';
    long pid = 0;
    long long desde = 0;
    char arquivo[256] = "";
    for (char *linha = strtok(bruto, "\n"); linha != NULL; linha = strtok(NULL, "\n")) {
        if (strncmp(linha, "pid=", 4) == 0) {
            pid = strtol(linha + 4, NULL, 10);
        } else if (strncmp(linha, "desde=", 6) == 0) {
            desde = strtoll(linha + 6, NULL, 10);
        } else if (strncmp(linha, "arquivo=", 8) == 0) {
            const char *nome = strrchr(linha + 8, '/');
            snprintf(arquivo, sizeof(arquivo), "%s", nome != NULL ? nome + 1 : linha + 8);
        }
    }
    char hora[16] = "?";
    time_t instante = (time_t)desde;
    struct tm local;
    if (desde > 0 && localtime_r(&instante, &local) != NULL) {
        strftime(hora, sizeof(hora), "%H:%M:%S", &local);
    }
    if (pid > 0) {
        snprintf(texto, tamanho, "pid %ld, %s, desde %s", pid, arquivo[0] ? arquivo : "?", hora);
    } else {
        snprintf(texto, tamanho, "o dono não se identificou");
    }
}

// Pega a trava (esperando na fila, por padrão) e devolve o descritor, que fica aberto até o fim do processo; -1 sem a
// trava, com *codigo dizendo se a captura segue (SAIDA_OK: o arquivo da trava não abriu, e ela segue com um aviso) ou
// para (SAIDA_OCUPADA, SAIDA_INTERROMPIDA). "o_que" é o arquivo da captura, gravado para quem esperar.
int pegar_a_trava(int sem_fila, double espera_maxima_s, const char *o_que, int *codigo) {
    *codigo = SAIDA_OK;
    int fd = open(CAMINHO_DA_TRAVA, O_RDWR | O_CREAT | O_CLOEXEC, 0644);
    if (fd < 0) {
        aviso("não deu para abrir a trava '%s' (%s): a captura segue sem ela, e outra ao mesmo tempo misturaria os "
              "blocos das duas.", CAMINHO_DA_TRAVA, strerror(errno));
        return -1;
    }
    if (flock(fd, LOCK_EX | LOCK_NB) != 0) {
        if (errno != EWOULDBLOCK) {
            aviso("a trava '%s' não funcionou (%s): a captura segue sem ela.", CAMINHO_DA_TRAVA, strerror(errno));
            close(fd);
            return -1;
        }
        char dono[320];
        descrever_o_dono_da_trava(fd, dono, sizeof(dono));
        if (sem_fila) {
            erro("outra captura está com a PRU (%s): com o --sem-fila, esta não espera.", dono);
            progresso("fim", ",\"codigo\":%d,\"motivo\":\"ocupada\"", SAIDA_OCUPADA);
            close(fd);
            *codigo = SAIDA_OCUPADA;
            return -1;
        }
        if (espera_maxima_s >= 0.0) {
            aviso("outra captura em andamento (%s): esperando ela terminar, no máximo %.0f s.", dono, espera_maxima_s);
        } else {
            aviso("outra captura em andamento (%s): esperando ela terminar (Ctrl+C desiste).", dono);
        }
        progresso("fila", ",\"espera_maxima_s\":%.1f", espera_maxima_s);
        double limite = espera_maxima_s >= 0.0 ? segundos_monotonicos() + espera_maxima_s : INFINITY;
        while (flock(fd, LOCK_EX | LOCK_NB) != 0) {
            if (errno != EWOULDBLOCK && errno != EINTR) {
                aviso("a trava '%s' não funcionou (%s): a captura segue sem ela.", CAMINHO_DA_TRAVA, strerror(errno));
                close(fd);
                return -1;
            }
            if (!manter_execucao) {
                erro("interrompida na fila: a PRU não foi tocada.");
                close(fd);
                *codigo = SAIDA_INTERROMPIDA;
                return -1;
            }
            if (segundos_monotonicos() >= limite) {
                erro("a outra captura não terminou em %.0f s (--esperar-no-maximo): esta desistiu.", espera_maxima_s);
                progresso("fim", ",\"codigo\":%d,\"motivo\":\"ocupada\"", SAIDA_OCUPADA);
                close(fd);
                *codigo = SAIDA_OCUPADA;
                return -1;
            }
            struct timespec passo = {0, 100 * 1000 * 1000};    // 100 ms: a fila não precisa de mais
            nanosleep(&passo, NULL);
        }
        detalhe("a outra captura terminou: a PRU é desta");
    }
    // Quem está com a trava, para quem chegar depois (e para a interface). O arquivo só muda com a trava na mão.
    char dono[512];
    int n = snprintf(dono, sizeof(dono), "pid=%ld\narquivo=%s\ndesde=%lld\n", (long)getpid(), o_que,
                     (long long)time(NULL));
    size_t tamanho = n < 0 ? 0u : (size_t)n < sizeof(dono) ? (size_t)n : sizeof(dono) - 1u;
    if (ftruncate(fd, 0) != 0 || pwrite(fd, dono, tamanho, 0) < 0) {
        detalhe("não deu para escrever quem está com a trava (%s)", strerror(errno));
    }
    return fd;
}
