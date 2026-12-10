/* O que o cabeçalho guarda do disco (firmware/modulos/sistema.c). O resto do módulo lê arquivos da placa: está em
 * tests/firmware/test_ler_adc_host.py. */
#include "modulos/sistema.h"

#include <stdint.h>
#include <string.h>
#include <sys/statvfs.h>

#include "conferir.h"
#include "modulos/cabecalho.h"

int main(void) {
    struct statvfs s;
    memset(&s, 0, sizeof(s));
    s.f_frsize = 4096;
    s.f_blocks = 1000;
    s.f_bavail = 250;
    uint32_t total = 0, livre = 0;
    espaco_em_disco(1, &s, &total, &livre);
    CONFERIR(total == 4000 && livre == 1000);
    espaco_em_disco(0, &s, &total, &livre);
    CONFERIR(total == VALOR_DESCONHECIDO && livre == VALOR_DESCONHECIDO);
    return resultado_dos_testes();
}
