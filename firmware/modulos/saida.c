#include "saida.h"

#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "execucao.h"
#include "terminal.h"

static int flags_do_fluxo = 0;          // as do stdout de quem chamou, devolvidas no fim: o pipe é dele também

// Devolve o fd do fluxo, ou -1 com o errno.
int abrir_saida_continua(void) {
    fflush(stdout);
    int fd = fcntl(STDOUT_FILENO, F_DUPFD_CLOEXEC, 3);
    if (fd < 0) {
        return -1;
    }
    int flags = fcntl(fd, F_GETFL);
    if (flags < 0 || dup2(STDERR_FILENO, STDOUT_FILENO) < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) {
        int erro_de_antes = errno;
        close(fd);
        errno = erro_de_antes;
        return -1;
    }
    flags_do_fluxo = flags;
    terminal_stdout = isatty(STDOUT_FILENO);
    cor_stdout = pode_usar_cor(STDOUT_FILENO);
    return fd;
}

void fechar_saida_continua(int fd) {
    fcntl(fd, F_SETFL, flags_do_fluxo);
    close(fd);
}

// Manda tudo pelo fluxo. Devolve 0, ou -1 com o errno: EPIPE (quem recebia fechou), ETIMEDOUT (parou de receber: nada
// andou por ESPERA_DA_SAIDA_S) ou o erro do write.
int enviar(int fd, const void *dados, size_t tamanho) {
    const uint8_t *resto = (const uint8_t *)dados;
    double ultimo_avanco = segundos_monotonicos();
    while (tamanho > 0) {
        ssize_t n = write(fd, resto, tamanho);
        if (n > 0) {
            resto += n;
            tamanho -= (size_t)n;
            ultimo_avanco = segundos_monotonicos();
            continue;
        }
        if (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) {
            return -1;
        }
        double espera = manter_execucao ? ESPERA_DA_SAIDA_S : ESPERA_DA_SAIDA_PARANDO_S;
        double falta = ultimo_avanco + espera - segundos_monotonicos();
        if (falta <= 0.0) {
            errno = ETIMEDOUT;
            return -1;
        }
        // [05/12/2026] De 100 em 100 ms no máximo: quem envia é a thread de gravação, que não recebe o sinal (o poll
        // não volta com EINTR no Ctrl+C): é assim que ela vê o manter_execucao mudar e passa à espera curta.
        int espera_ms = (int)(1e3 * falta) + 1;
        struct pollfd saida = {.fd = fd, .events = POLLOUT, .revents = 0};
        if (poll(&saida, 1, espera_ms < 100 ? espera_ms : 100) < 0 && errno != EINTR) {
            return -1;
        }
    }
    return 0;
}

// A saída fechou ou parou de receber: quem recebia a captura se foi (o código 6, e não um erro de escrita).
int saida_se_foi(int erro_da_escrita) {
    return erro_da_escrita == EPIPE || erro_da_escrita == ETIMEDOUT;
}

// --progresso-json: uma linha por evento no stderr ({"evento":"inicio"|"bloco"|"fim", ...}), escrita de uma vez (o
// stderr não tem buffer) e depois do texto pendente do stdout (na saída contínua os dois vão para o mesmo lugar). Só
// números, listas de números e palavras fixas: nada a escapar.
#define PROGRESSO_FORMATO 1u              // a versão das linhas: um campo novo não a muda; um que mude de sentido, sim

__attribute__((format(printf, 2, 3)))
void progresso(const char *evento, const char *formato, ...) {
    if (!progresso_json) {
        return;
    }
    char linha[1024];
    int n = snprintf(linha, sizeof(linha), "{\"evento\":\"%s\",\"formato\":%u", evento, PROGRESSO_FORMATO);
    va_list args;
    va_start(args, formato);
    int resto = vsnprintf(linha + n, sizeof(linha) - (size_t)n - 2u, formato, args);
    va_end(args);
    if (resto < 0 || (size_t)(n + resto) >= sizeof(linha) - 2u) {
        return;                         // não cabe: nunca acontece com os campos de hoje, e meia linha não é JSON
    }
    memcpy(linha + n + resto, "}\n", 3);
    fflush(stdout);
    fputs(linha, stderr);
}

// Uma lista JSON de números ("[1,0]"), em texto, para os campos de progresso().
const char *lista_json(char *texto, size_t tamanho, const unsigned long long *valores, int n) {
    size_t usado = (size_t)snprintf(texto, tamanho, "[");
    for (int k = 0; k < n && usado < tamanho; k++) {
        usado += (size_t)snprintf(texto + usado, tamanho - usado, "%s%llu", k ? "," : "", valores[k]);
    }
    if (usado < tamanho) {
        snprintf(texto + usado, tamanho - usado, "]");
    }
    return texto;
}

#define LARGURA_BARRA 24

void mostrar_progresso(unsigned long long feitos, unsigned long long total, double segundos_por_bloco) {
    if (!terminal_stdout || progresso_json) {
        return;
    }
    printf("\r\033[K  %sCapturando%s  ", ansi(stdout, NEGRITO), fim_ansi(stdout));
    if (total > 0) {
        unsigned long long cheios = feitos * LARGURA_BARRA / total;
        fputs(ansi(stdout, CIANO), stdout);
        for (unsigned long long k = 0; k < LARGURA_BARRA; k++) {
            fputs(k < cheios ? "█" : "░", stdout);
        }
        printf("%s  %llu/%llu %s · %.1f de %.1f s", fim_ansi(stdout), feitos, total, plural(total, "bloco", "blocos"),
               (double)feitos * segundos_por_bloco, (double)total * segundos_por_bloco);
    } else {
        printf("%llu %s · %.1f s %s(Ctrl+C para parar e salvar)%s", feitos, plural(feitos, "bloco", "blocos"),
               (double)feitos * segundos_por_bloco, ansi(stdout, FRACO), fim_ansi(stdout));
    }
    fflush(stdout);
    progresso_ativo = 1;
}
