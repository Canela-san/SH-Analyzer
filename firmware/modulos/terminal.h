/*
 * O que o ler_adc escreve para quem o roda: erros e avisos no stderr, o resumo e os detalhes no stdout.
 */
#ifndef LER_ADC_TERMINAL_H
#define LER_ADC_TERMINAL_H

#include <stddef.h>
#include <stdio.h>

enum estilo { NEGRITO, FRACO, VERMELHO, VERDE, AMARELO, CIANO };

extern int verboso;             // -v: os detalhes
extern int progresso_json;      // --progresso-json: uma linha JSON por bloco no stderr, e nenhuma barra
extern int terminal_stdout;     // stdout é um terminal: barra de progresso
extern int cor_stdout;
extern int cor_stderr;
extern int progresso_ativo;     // a última linha do stdout é a barra (\r): limpá-la antes de qualquer outro texto

const char *ansi(FILE *f, enum estilo e);
const char *fim_ansi(FILE *f);
int pode_usar_cor(int fd);
void limpar_progresso(void);
const char *plural(unsigned long long n, const char *singular, const char *plural_);
__attribute__((format(printf, 1, 2)))
void erro(const char *formato, ...);
__attribute__((format(printf, 1, 2)))
void aviso(const char *formato, ...);
__attribute__((format(printf, 2, 3)))
void campo(const char *rotulo, const char *formato, ...);
__attribute__((format(printf, 1, 2)))
void detalhe(const char *formato, ...);
__attribute__((format(printf, 1, 2)))
void feito(const char *formato, ...);
const char *texto_de_duracao(char *texto, size_t tamanho, double segundos);

#endif
