/*
 * Os números do ler_adc que mais de um módulo usa: os padrões, os limites e os códigos de saída.
 */
#ifndef LER_ADC_CONSTANTES_H
#define LER_ADC_CONSTANTES_H

#define CANAL_PADRAO 1                  // o canal de tensão da placa
#define BLOCOS_PADRAO 1
#define DURACAO_MAXIMA_S 31536000.0     // --duracao: um ano (8760h); acima, e com nan ou inf, a conta dos blocos não vale
// 200 MHz ÷ 500, exata: Nyquist de 200 kHz com 1 canal, acima da banda de supraharmônicos (até 150 kHz).
#define FREQUENCIA_PADRAO_HZ 400000u
#define FREQUENCIA_MAXIMA_HZ 500000u    // o ADS8688 converte no máximo 500 kS/s no total

// Teto da PRU: o menor período, em ticks de 5 ns, com toda amostra no ciclo exato da grade, medido na placa com as
// esperas de CS padrão: 477 no SPI rápido (419,3 kS/s, T7g) e 610 no lento (327,9 kS/s, T7f). Abaixo dele as
// amostras atrasam e a taxa real fica menor que a do cabeçalho; ver teto_ticks_da_pru() para outras esperas.
#define TETO_TICKS_SPI_RAPIDO 477u
#define TETO_TICKS_SPI_LENTO  610u

#define PRU_CLOCK_HZ 200000000u
#define BUFFERS_PING_PONG 2u            // buffers (de até SAMPLES_PER_BUFFER amostras) que a PRU alterna na DDR

// --- Códigos de saída -------------------------------------------------------------------------------------------------
#define SAIDA_OK 0
#define SAIDA_ERRO 1
#define SAIDA_USO 2
#define SAIDA_SOBRESCRITO 3             // buffers sobrescritos: amostras perdidas
#define SAIDA_ADC_MUDO 4
#define SAIDA_INTERROMPIDA 5            // um sinal parou a captura antes dos blocos pedidos: o .bin está mais curto
#define SAIDA_FECHADA 6                 // -o -: quem recebia o fluxo parou (EPIPE); do outro lado, os blocos que chegaram
#define SAIDA_OCUPADA 7                 // outra captura está com a PRU: o --sem-fila, ou o --esperar-no-maximo venceu

#endif
