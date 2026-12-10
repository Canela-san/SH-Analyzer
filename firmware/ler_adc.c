/*
 * ler_adc -- captura do SH-Analyzer na BeagleBone.
 *
 * A PRU0 (spi_core.asm) lê o ADS8688 pelo SPI numa grade de tempo exata e enche, alternando, dois buffers na DDR. Este
 * programa prepara a placa (pinos da PRU, memória reservada), configura e reinicia a PRU, grava cada buffer cheio num
 * .bin (cabeçalho de 4096 bytes + amostras de 16 bits intercaladas por canal) e confere a integridade da captura.
 *
 *   sudo ./ler_adc [FREQUENCIA [CANAIS]] [opções]        (./ler_adc --help)
 *
 * Aqui só se escolhe o que fazer; cada assunto está num módulo (modulos/, com o mapa em docs/software-architecture.md).
 * O contrato com a PRU está em memoria_pru.h; o formato do .bin, em modulos/cabecalho.h (lido por
 * scripts/supraharmonicos/cabecalho.py; tests/firmware/test_contrato_firmware.py confere os dois lados).
 */
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "modulos/captura.h"
#include "modulos/constantes.h"
#include "modulos/execucao.h"
#include "modulos/parsing.h"
#include "modulos/resumo.h"
#include "modulos/terminal.h"
#include "modulos/verificar.h"

int main(int argc, char *argv[]) {
    instalar_sinais();
    setvbuf(stdout, NULL, _IOLBF, 0);   // num log (2>&1), stdout e stderr na ordem em que aconteceram

    terminal_stdout = isatty(STDOUT_FILENO);
    cor_stdout = pode_usar_cor(STDOUT_FILENO);
    cor_stderr = pode_usar_cor(STDERR_FILENO);

    if (argc > 1 && strcmp(argv[1], "verificar") == 0) {
        return executar_verificacao(argc - 1, argv + 1, argv[0]);
    }
    if (argc > 1 && (strcmp(argv[1], "resumo") == 0 || strcmp(argv[1], "--resumo") == 0)) {
        return executar_resumo(argc - 1, argv + 1, argv[0]);
    }
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) {
            imprimir_ajuda(argv[0]);
            return SAIDA_OK;
        }
    }

    struct configuracao config;
    int codigo = analisar_argumentos(argc, argv, &config);
    return codigo == SAIDA_OK ? executar_captura(&config, argc, argv) : codigo;
}
