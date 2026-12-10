/*
 * O fuzzer do 'ler_adc resumo': a entrada é um .bin (o cabeçalho e as amostras), cortado ou estragado de qualquer
 * jeito. O mesmo arranjo do fuzz_parsing.c.
 */
#define _GNU_SOURCE
#include "modulos/resumo.h"

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>

#include "modulos/constantes.h"

int LLVMFuzzerTestOneInput(const uint8_t *dados, size_t tamanho);

int LLVMFuzzerTestOneInput(const uint8_t *dados, size_t tamanho) {
    static int fd = -1;
    static char caminho[64];
    if (fd < 0) {
        fd = memfd_create("captura.bin", 0);
        if (fd < 0) {
            abort();
        }
        snprintf(caminho, sizeof(caminho), "/proc/self/fd/%d", fd);
    }
    if (ftruncate(fd, 0) != 0 || pwrite(fd, dados, tamanho, 0) != (ssize_t)tamanho) {
        abort();
    }
    char resumo[] = "resumo", amostras[] = "--amostras", todas[] = "0";
    char *argv[] = {resumo, amostras, todas, caminho, NULL};
    int codigo = executar_resumo(4, argv, "ler_adc");
    if (codigo != SAIDA_OK && codigo != SAIDA_ERRO && codigo != SAIDA_USO) {
        abort();
    }
    return 0;
}
