#include "terminal.h"

#include <stdarg.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

// stdout: o resumo da captura, o progresso e, com -v, os detalhes. stderr: avisos e erros. Cores e a barra de progresso
// só num terminal (fora dele, como nos logs do varrer_taxa.sh e do calibrar_sonda.sh, o texto sai limpo). Na saída
// contínua (-o -) o stdout é o da captura, e o texto todo vai para o stderr (abrir_saida_continua).

int verboso = 0;
int progresso_json = 0;
int terminal_stdout = 0;
int cor_stdout = 0;
int cor_stderr = 0;
int progresso_ativo = 0;

static const char *const CODIGOS_ANSI[] = {"\033[1m", "\033[2m", "\033[31m", "\033[32m", "\033[33m", "\033[36m"};

static int usa_cor(FILE *f) { return f == stderr ? cor_stderr : cor_stdout; }

const char *ansi(FILE *f, enum estilo e) { return usa_cor(f) ? CODIGOS_ANSI[e] : ""; }

const char *fim_ansi(FILE *f) { return usa_cor(f) ? "\033[0m" : ""; }

int pode_usar_cor(int fd) {
    const char *term = getenv("TERM");
    return isatty(fd) && getenv("NO_COLOR") == NULL && term != NULL && strcmp(term, "dumb") != 0;
}

void limpar_progresso(void) {
    if (progresso_ativo) {
        fputs("\r\033[K", stdout);
        fflush(stdout);
        progresso_ativo = 0;
    }
}

const char *plural(unsigned long long n, const char *singular, const char *plural_) {
    return n == 1 ? singular : plural_;
}

__attribute__((format(printf, 1, 2)))
void erro(const char *formato, ...) {
    limpar_progresso();
    fflush(stdout);
    fprintf(stderr, "%s%sErro:%s ", ansi(stderr, NEGRITO), ansi(stderr, VERMELHO), fim_ansi(stderr));
    va_list args;
    va_start(args, formato);
    vfprintf(stderr, formato, args);
    va_end(args);
    fputc('\n', stderr);
}

__attribute__((format(printf, 1, 2)))
void aviso(const char *formato, ...) {
    limpar_progresso();
    fflush(stdout);
    fprintf(stderr, "%s%sAviso:%s ", ansi(stderr, NEGRITO), ansi(stderr, AMARELO), fim_ansi(stderr));
    va_list args;
    va_start(args, formato);
    vfprintf(stderr, formato, args);
    va_end(args);
    fputc('\n', stderr);
}

// Uma linha "rótulo  valor" do resumo (sempre exibida). O rótulo é alinhado em colunas, não em bytes (UTF-8).
#define LARGURA_ROTULO 12

__attribute__((format(printf, 2, 3)))
void campo(const char *rotulo, const char *formato, ...) {
    limpar_progresso();
    int colunas = 0;
    for (const char *p = rotulo; *p; p++) {
        colunas += ((unsigned char)*p & 0xC0u) != 0x80u;
    }
    printf("  %s%s%*s%s ", ansi(stdout, FRACO), rotulo, colunas < LARGURA_ROTULO ? LARGURA_ROTULO - colunas : 0, "",
           fim_ansi(stdout));
    va_list args;
    va_start(args, formato);
    vprintf(formato, args);
    va_end(args);
    putchar('\n');
}

// Um detalhe (só com -v).
__attribute__((format(printf, 1, 2)))
void detalhe(const char *formato, ...) {
    if (!verboso) {
        return;
    }
    limpar_progresso();
    printf("  %s·%s ", ansi(stdout, FRACO), fim_ansi(stdout));
    va_list args;
    va_start(args, formato);
    vprintf(formato, args);
    va_end(args);
    putchar('\n');
}

// Uma etapa concluída que vale mostrar sempre (ex.: pinos reconfigurados).
__attribute__((format(printf, 1, 2)))
void feito(const char *formato, ...) {
    limpar_progresso();
    printf("  %s✓%s ", ansi(stdout, VERDE), fim_ansi(stdout));
    va_list args;
    va_start(args, formato);
    vprintf(formato, args);
    va_end(args);
    putchar('\n');
}

// Uma duração para ler: "250 ms" abaixo de 1 s (com um decimal abaixo de 10 ms), "2.621 s" a partir dele.
const char *texto_de_duracao(char *texto, size_t tamanho, double segundos) {
    if (segundos < 1.0) {
        snprintf(texto, tamanho, segundos < 0.01 ? "%.1f ms" : "%.0f ms", 1e3 * segundos);
    } else {
        snprintf(texto, tamanho, "%.3f s", segundos);
    }
    return texto;
}
