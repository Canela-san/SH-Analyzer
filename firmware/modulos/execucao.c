#include "execucao.h"

#include <signal.h>
#include <time.h>

volatile sig_atomic_t manter_execucao = 1;
volatile sig_atomic_t sinal_recebido = 0;

// SIGINT (Ctrl+C), SIGTERM e SIGHUP (o ssh caiu): o laço sai entre dois blocos e o cabeçalho final é reescrito.
static void lidar_interrupcao(int sinal) {
    sinal_recebido = sinal;
    manter_execucao = 0;
}

// [11/11/2026] Um SIGHUP que já chega IGNORADO continua ignorado, como manda o costume (nohup): é assim que o
// coletar.sh ('trap "" HUP') pede que a captura em curso termine mesmo se a conexão cair. Até aqui o ler_adc instalava
// o seu tratador por cima, a queda do ssh cortava a captura no bloco seguinte e ela saía com o código 0, como se
// estivesse inteira.
void instalar_sinais(void) {
    signal(SIGINT, lidar_interrupcao);
    signal(SIGTERM, lidar_interrupcao);
    if (signal(SIGHUP, lidar_interrupcao) == SIG_IGN) {
        signal(SIGHUP, SIG_IGN);
    }
    signal(SIGPIPE, SIG_IGN);       // um '| tee' que morreu com o ssh não pode matar o ler_adc antes do cabeçalho final
}

double segundos_monotonicos(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + (double)t.tv_nsec * 1e-9;
}
